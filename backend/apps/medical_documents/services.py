"""Owner-scoped persistence only. No OCR/network/processing dispatch."""
from datetime import timedelta
import hashlib
import json
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db import connection, transaction
from django.utils import timezone

from .errors import DocumentError
from .models import MedicalDocument, DocumentStatus, UploadIdempotencyBinding
from .storage import private_storage, private_root, new_key, KEY

# App-specific PostgreSQL lock serializes blob writes and orphan reconciliation.
STORAGE_LOCK = 622884493124700118


def lock_storage():
    if connection.vendor != 'postgresql':
        raise DocumentError('configuration_unavailable', 'PostgreSQL is required for document persistence.', 503)
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL lock_timeout = '5s'")
        cursor.execute('SELECT pg_advisory_xact_lock(%s)', [STORAGE_LOCK])


def upload_document(user, key, validated, metadata):
    fingerprint = hashlib.sha256(json.dumps({**metadata, 'original_name': validated['original_name'],
        'content_sha256': validated['content_sha256'], 'mime_type': validated['mime_type']},
        sort_keys=True, separators=(',', ':'), default=str).encode()).hexdigest()
    stored_key = None
    try:
        with transaction.atomic():
            lock_storage()
            get_user_model().objects.select_for_update().get(pk=user.pk)
            binding = UploadIdempotencyBinding.objects.filter(owner=user, key=key).first()
            if binding:
                document = MedicalDocument.objects.select_for_update().get(pk=binding.document_id, owner=user)
                if binding.revoked_at or document.deletion_requested_at:
                    raise DocumentError('upload_deleted', 'This upload was deleted; its idempotency key cannot be reused.', 410)
                if binding.fingerprint != fingerprint:
                    raise DocumentError('idempotency_conflict', 'This upload key belongs to different content or metadata.', 409)
                return document, False
            stored_key = private_storage.save(new_key(validated['extension']), ContentFile(validated['content']))
            document = MedicalDocument.objects.create(owner=user, original=stored_key,
                **{k: validated[k] for k in ('original_name', 'mime_type', 'size_bytes', 'page_count', 'content_sha256')},
                **metadata)
            UploadIdempotencyBinding.objects.create(owner=user, key=key, document=document, fingerprint=fingerprint)
        return document, True
    except BaseException:
        if stored_key:
            try:
                private_storage.delete(stored_key)
            except OSError:
                # Managed orphan reconciliation retries after an approved grace/purge policy.
                pass
        raise


def owned_document(user, pk, *, include_deleted=False, lock=False):
    queryset = MedicalDocument.objects.filter(owner=user, pk=pk)
    if not include_deleted:
        queryset = queryset.filter(deletion_requested_at__isnull=True)
    if lock:
        queryset = queryset.select_for_update()
    document = queryset.first()
    if document is None:
        raise DocumentError('not_found', 'Document not found.', 404)
    return document


@transaction.atomic
def update_metadata(user, pk, changes):
    document = owned_document(user, pk, lock=True)
    expected = changes.pop('expected_revision')
    if document.revision != expected:
        raise DocumentError('revision_conflict', 'Document changed; reload before editing.', 409)
    for name, value in changes.items():
        setattr(document, name, value)
    document.revision += 1
    document.save(update_fields=[*changes, 'revision', 'updated_at'])
    return document


@transaction.atomic
def request_deletion(user, pk):
    document = owned_document(user, pk, include_deleted=True, lock=True)
    if document.deletion_requested_at is None:
        document.status = DocumentStatus.DELETION_REQUESTED
        document.deletion_requested_at = timezone.now()
        document.revision += 1
        document.attempt_token = None
        document.lease_expires_at = None
        document.save(update_fields=['status', 'deletion_requested_at', 'revision', 'attempt_token', 'lease_expires_at', 'updated_at'])
        document.processing_attempts.filter(status='processing').update(status='cancelled',
            error_code='document_deleted', finished_at=document.deletion_requested_at)
        UploadIdempotencyBinding.objects.filter(document=document, owner=user).update(revoked_at=document.deletion_requested_at)
    return document


def reconcile(*, execute=False, limit=100):
    if execute and (not settings.MEDICAL_DOCUMENT_PURGE_ENABLED or settings.MEDICAL_DOCUMENT_RETENTION_SECONDS is None):
        raise DocumentError('purge_policy_required', 'Permanent purge requires an approved retention and storage policy.', 503)
    retention = settings.MEDICAL_DOCUMENT_RETENTION_SECONDS or 0
    if not isinstance(retention, int) or retention < 0:
        raise DocumentError('purge_policy_required', 'Invalid purge retention policy.', 503)
    summary = {'dry_run': not execute, 'eligible_documents': 0, 'purged_documents': 0,
               'orphan_files': 0, 'purged_orphans': 0, 'missing_originals': 0, 'failures': 0}
    with transaction.atomic():
        lock_storage()
        eligible = MedicalDocument.objects.filter(deletion_requested_at__lte=timezone.now()-timedelta(seconds=retention), purged_at__isnull=True).order_by('deletion_requested_at')[:limit]
        for candidate in eligible:
            summary['eligible_documents'] += 1
            if not execute:
                continue
            document = MedicalDocument.objects.select_for_update().get(pk=candidate.pk)
            try:
                private_storage.delete(document.original.name)
            except OSError:
                summary['failures'] += 1
                continue
            document.reviews.all().delete()
            document.processing_attempts.all().delete()
            document.original = ''
            document.original_name = ''
            document.title = ''
            document.document_type = 'unknown'
            document.notes = ''
            document.provider = ''
            document.patient_reported_date = None
            document.content_sha256 = ''
            document.extracted_json = {}
            document.ocr_warnings = []
            document.failure_code = document.failure_message = ''
            document.failure_retryable = False
            document.extraction_version = 0
            document.attempt_count = 0
            document.attempt_token = None
            document.next_attempt_at = None
            document.lease_expires_at = None
            document.processing_started_at = None
            document.processing_completed_at = None
            document.purged_at = timezone.now()
            document.revision += 1
            document.save()
            UploadIdempotencyBinding.objects.filter(document=document).update(fingerprint='')
            summary['purged_documents'] += 1
        referenced = set(MedicalDocument.objects.exclude(original='').values_list('original', flat=True))
        root = private_root()
        objects = root / 'objects'
        for document in MedicalDocument.objects.filter(deletion_requested_at__isnull=True).only('original'):
            if not private_storage.exists(document.original.name):
                summary['missing_originals'] += 1
        # Managed layout only; arbitrary pre-existing files are never traversed/deleted.
        if objects.is_dir() and not objects.is_symlink():
            for shard in objects.iterdir():
                if not shard.is_dir() or shard.is_symlink():
                    continue
                for file in shard.iterdir():
                    key = file.relative_to(root).as_posix()
                    if not KEY.fullmatch(key) or file.is_symlink() or not file.is_file() or key in referenced:
                        continue
                    if timezone.now().timestamp()-file.stat().st_mtime < getattr(settings, 'MEDICAL_DOCUMENT_ORPHAN_GRACE_SECONDS', 86400):
                        continue
                    summary['orphan_files'] += 1
                    if execute and summary['purged_orphans'] < limit:
                        try:
                            private_storage.delete(key)
                            summary['purged_orphans'] += 1
                        except OSError:
                            summary['failures'] += 1
    return summary
