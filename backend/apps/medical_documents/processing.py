"""PostgreSQL durable work, short transactions, bounded HTTP and fenced commits."""
from dataclasses import dataclass
from datetime import timedelta
import hashlib
import hmac
from uuid import uuid4

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from .errors import DocumentError
from .models import MedicalDocument, DocumentProcessingAttempt, DocumentRetryBinding
from .ocr_client import OCRClient, OCRFailure, MESSAGES, configuration
from .ocr_contracts import validate_result, CONTRACT_VERSION
from .services import owned_document
from .storage import private_root, private_storage


@dataclass(frozen=True)
class Claim:
    document_id: object
    token: object
    revision: int
    original: str
    mime_type: str
    document_type: str
    page_count: int
    size_bytes: int
    sha256: str


def require_postgresql():
    if connection.vendor != 'postgresql':
        raise DocumentError('configuration_unavailable', 'PostgreSQL is required for document processing.', 503)


def retry_eligible(document):
    return bool(settings.VEDOCR_ENABLED and settings.MEDICAL_DOCUMENTS_ENABLED and
                document.status == 'failed' and document.failure_retryable and
                not document.deletion_requested_at and document.attempt_count < settings.MEDICAL_DOCUMENT_MAX_ATTEMPTS)


def backoff(number, config):
    return min(300, config.retry_base * 2 ** max(0, number - 1))


def transition_failure(document, code, retryable, config, now):
    document.failure_code, document.failure_message = code, MESSAGES[code]
    document.failure_retryable = retryable
    document.attempt_token = None
    document.lease_expires_at = None
    document.processing_completed_at = now
    document.revision += 1
    if retryable and document.attempt_count < config.auto_attempts:
        document.status = 'queued'
        document.next_attempt_at = now + timedelta(seconds=backoff(document.attempt_count, config))
    else:
        document.status = 'failed'
        document.next_attempt_at = None
    document.save()


@transaction.atomic
def recover_expired(config=None, *, limit=100):
    config = config or configuration()
    require_postgresql()
    now = timezone.now()
    rows = list(MedicalDocument.objects.select_for_update(skip_locked=True).filter(
        status='processing', deletion_requested_at__isnull=True, lease_expires_at__lte=now).order_by('lease_expires_at')[:limit])
    for document in rows:
        DocumentProcessingAttempt.objects.filter(pk=document.attempt_token, document=document, status='processing').update(
            status='failed', error_code='worker_lease_expired', finished_at=now)
        transition_failure(document, 'worker_lease_expired', True, config, now)
    return len(rows)


@transaction.atomic
def claim_next(config=None):
    config = config or configuration()
    require_postgresql()
    now = timezone.now()
    eligible = MedicalDocument.objects.filter(status='queued', deletion_requested_at__isnull=True,
        attempt_count__lt=config.max_attempts, owner__is_active=True, owner__is_staff=False,
        owner__is_superuser=False, owner__doctor_profile__isnull=True).exclude(owner__care_memberships__is_active=True)
    document = eligible.filter(Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now)).select_for_update(
        skip_locked=True, of=('self',)).order_by('uploaded_at', 'id').first()
    if document is None:
        return None
    token = uuid4()
    lease = now + timedelta(seconds=config.lease)
    DocumentProcessingAttempt.objects.create(id=token, document=document, number=document.attempt_count + 1,
        status='processing', started_at=now, lease_expires_at=lease, request_id=token, contract_version=CONTRACT_VERSION)
    document.attempt_count += 1
    document.attempt_token = token
    document.lease_expires_at = lease
    document.status = 'processing'
    document.processing_started_at = now
    document.processing_completed_at = None
    document.next_attempt_at = None
    document.failure_code = document.failure_message = ''
    document.failure_retryable = False
    document.revision += 1
    document.save()
    return Claim(document.pk, token, document.revision, document.original.name, document.mime_type,
                 document.document_type, document.page_count, document.size_bytes, document.content_sha256)


@transaction.atomic
def finish(claim, *, config, result=None, failure=None):
    require_postgresql()
    now = timezone.now()
    document = MedicalDocument.objects.select_for_update().filter(pk=claim.document_id,
        deletion_requested_at__isnull=True, status='processing', attempt_token=claim.token,
        lease_expires_at__gt=now).first()
    if document is None:
        return False
    attempt = DocumentProcessingAttempt.objects.select_for_update().filter(pk=claim.token, document=document, status='processing').first()
    if attempt is None:
        return False
    if document.revision != claim.revision:
        failure = OCRFailure('document_changed', True)
    attempt.finished_at = now
    if failure is not None:
        attempt.status, attempt.error_code = 'failed', failure.code
        attempt.save(update_fields=['finished_at', 'status', 'error_code'])
        transition_failure(document, failure.code, failure.retryable, config, now)
    else:
        payload, status = result
        document.extracted_json = payload
        document.ocr_warnings = payload['warnings']
        document.extraction_version += 1
        document.status = status
        document.verified, document.review_required = False, True
        document.processing_completed_at = now
        document.attempt_token = None
        document.lease_expires_at = None
        document.next_attempt_at = None
        document.failure_code = document.failure_message = ''
        document.failure_retryable = False
        document.revision += 1
        document.save()
        attempt.status = 'completed'
        attempt.engine_profile = ','.join(sorted({page['engine'] for page in payload['pages']}))[:40]
        attempt.save(update_fields=['finished_at', 'status', 'engine_profile'])
    return True


def process_one(*, client=None):
    # Enforce the contract even when called by another command or test harness.
    if connection.in_atomic_block:
        raise DocumentError('transaction_not_allowed', 'Processing must run outside a database transaction.', 503)
    config = configuration()
    require_postgresql()
    private_root()
    recover_expired(config)
    claim = claim_next(config)
    if claim is None:
        return {'claimed': False, 'saved': False}
    result, failure = None, None
    try:
        # Avoid sending a document already revoked before its HTTP request starts.
        if not MedicalDocument.objects.filter(pk=claim.document_id, status='processing', attempt_token=claim.token,
                revision=claim.revision, deletion_requested_at__isnull=True, lease_expires_at__gt=timezone.now()).exists():
            return {'claimed': True, 'saved': False}
        try:
            source = private_storage.open(claim.original, 'rb')
        except OSError:
            raise OCRFailure('original_unavailable', True) from None
        with source:
            digest, count = hashlib.sha256(), 0
            while chunk := source.read(65536):
                count += len(chunk)
                if count > 10485760:
                    raise OCRFailure('original_integrity_error')
                digest.update(chunk)
            if count != claim.size_bytes or not hmac.compare_digest(digest.hexdigest(), claim.sha256):
                raise OCRFailure('original_integrity_error')
            source.seek(0)
            raw = (client or OCRClient(config)).extract(source, mime_type=claim.mime_type,
                extension=claim.original.rsplit('.', 1)[-1], document_type=claim.document_type, request_id=claim.token)
        result = validate_result(raw, page_count=claim.page_count)
    except OCRFailure as exc:
        failure = exc
    except Exception:
        # Never store/log arbitrary HTTP/decoder exceptions containing source data.
        failure = OCRFailure('ocr_internal_error')
    saved = finish(claim, config=config, result=result, failure=failure)
    return {'claimed': True, 'saved': saved}


@transaction.atomic
def request_retry(user, pk, key, expected_revision):
    config = configuration()
    require_postgresql()
    # Serialize the owner/key namespace across different documents too.
    from django.contrib.auth import get_user_model
    get_user_model().objects.select_for_update().get(pk=user.pk)
    document = owned_document(user, pk, lock=True)
    binding = DocumentRetryBinding.objects.filter(owner=user, key=key).first()
    if binding:
        if binding.document_id != document.pk or binding.expected_revision != expected_revision:
            raise DocumentError('idempotency_conflict', 'This retry key belongs to a different action.', 409)
        return document, False
    if document.revision != expected_revision:
        raise DocumentError('revision_conflict', 'Document changed; reload before retrying.', 409)
    if not retry_eligible(document):
        raise DocumentError('retry_not_allowed', 'This document is not eligible for another processing attempt.', 409)
    document.status = 'queued'
    document.next_attempt_at = timezone.now()
    document.processing_completed_at = None
    document.failure_code = document.failure_message = ''
    document.failure_retryable = False
    document.revision += 1
    document.save()
    DocumentRetryBinding.objects.create(owner=user, document=document, key=key, expected_revision=expected_revision)
    return document, True
