from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO
from pathlib import Path
import hashlib
import json
import os
import tempfile
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured, SuspiciousFileOperation, ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, connections, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from PIL import Image
from pypdf import PdfWriter
from rest_framework.test import APIClient
from apps.authentication.sessions import SessionAccessToken as AccessToken

from ..errors import DocumentError
from ..models import MedicalDocument, DocumentProcessingAttempt, DocumentReview, UploadIdempotencyBinding
from ..services import reconcile
from ..storage import private_root, private_storage, initialize_root, new_key
from ..validators import validate_upload, MAX_BYTES

BASE = '/api/medical-documents/'


def image_bytes(kind='PNG', color='white'):
    output = BytesIO()
    Image.new('RGB', (16, 16), color).save(output, kind)
    return output.getvalue()


def pdf_bytes(pages=1, encrypted=False):
    output = BytesIO()
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    if encrypted:
        writer.encrypt('synthetic-test-password')
    writer.write(output)
    return output.getvalue()


def client_for(user):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION='Bearer ' + str(AccessToken.for_user(user)))
    return client


class StorageFixture:
    def setUp(self):
        super().setUp()
        folder = Path(os.environ['MEDDOC_ISOLATED_ROOT']) / 'cases'
        folder.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='synthetic-', dir=folder)
        self.root = Path(self.temp.name) / 'private'
        self.override = override_settings(MEDICAL_DOCUMENT_PRIVATE_ROOT=str(self.root))
        self.override.enable()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.override.disable)
        self.a = get_user_model().objects.create_user(username='patient-a', password='synthetic')
        self.b = get_user_model().objects.create_user(username='patient-b', password='synthetic')
        self.client = client_for(self.a)
        self.other = client_for(self.b)
        self.content = image_bytes()
        self.key = uuid4()

    def upload(self, content=None, name='report.png', mime='image/png', key=None, client=None, **fields):
        return (client or self.client).post(BASE, {'file': SimpleUploadedFile(name, self.content if content is None else content, mime),
                                                 **fields}, format='multipart', HTTP_IDEMPOTENCY_KEY=str(key or self.key))

    def document(self):
        response = self.upload()
        self.assertEqual(response.status_code, 202, response.content)
        return MedicalDocument.objects.get(pk=response.data['id'])

    def blobs(self):
        return list(self.root.glob('objects/*/*'))

    def assert_no_uploads(self):
        self.assertFalse(MedicalDocument.objects.exists())
        self.assertEqual(self.blobs(), [])
        self.assertEqual(list((self.root / '.incoming').glob('*')), [])


class MedicalDocumentAPITests(StorageFixture, TestCase):
    def test_upload_is_durable_queued_without_processing(self):
        document = self.document()
        self.assertEqual(document.owner, self.a)
        self.assertEqual(document.status, 'queued')
        self.assertFalse(document.verified)
        self.assertTrue(document.review_required)
        self.assertEqual(document.content_sha256, hashlib.sha256(self.content).hexdigest())
        self.assertEqual(document.page_count, 1)
        self.assertFalse(DocumentProcessingAttempt.objects.exists())
        self.assertFalse(DocumentReview.objects.exists())
        self.assertEqual(UploadIdempotencyBinding.objects.get().document, document)
        self.assertEqual(Path(document.original.path).read_bytes(), self.content)
        self.assertFalse(self.client.get(BASE + str(document.pk) + '/').data['processing_enabled'])

    def test_owner_can_get_details_list_and_exact_original(self):
        document = self.document()
        listing = self.client.get(BASE)
        self.assertEqual([r['id'] for r in listing.data['results']], [str(document.pk)])
        self.assertIsNone(listing.data['next_offset'])
        response = self.client.get(BASE + str(document.pk) + '/content/?download=1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b''.join(response.streaming_content), self.content)
        self.assertIn('attachment', response['Content-Disposition'])
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')

    def test_foreign_and_nonexistent_operations_indistinguishable(self):
        document = self.document()
        for suffix, method, payload in [('/', 'get', None), ('/content/', 'get', None),
                ('/', 'patch', {'expected_revision': 1, 'title': 'Attempt'}), ('/', 'delete', None)]:
            responses = []
            for pk in (document.pk, uuid4()):
                kwargs = {'data': payload, 'format': 'json'} if payload else {}
                response = getattr(self.other, method)(BASE + str(pk) + suffix, **kwargs)
                self.assertEqual(response.status_code, 404)
                responses.append(response.data['error'])
            self.assertEqual(*responses)

    def test_switching_accounts_changes_history_and_revokes_old_access(self):
        document = self.document()
        self.client.credentials(HTTP_AUTHORIZATION='Bearer ' + str(AccessToken.for_user(self.b)))
        self.assertEqual(self.client.get(BASE).data['results'], [])
        self.assertEqual(self.client.get(BASE + str(document.pk) + '/').status_code, 404)
        self.assertEqual(self.client.get(BASE + f'uploads/{self.key}/').status_code, 404)

    def test_anonymous_all_routes_rejected(self):
        document = self.document()
        client = APIClient()
        requests = [('get', BASE), ('post', BASE), ('get', BASE + str(document.pk) + '/'),
                    ('get', BASE + str(document.pk) + '/content/'), ('patch', BASE + str(document.pk) + '/'),
                    ('delete', BASE + str(document.pk) + '/'), ('get', BASE + f'uploads/{self.key}/')]
        for method, path in requests:
            self.assertEqual(getattr(client, method)(path).status_code, 401)

    def test_invalid_jwt(self):
        self.client.credentials(HTTP_AUTHORIZATION='Bearer invalid')
        self.assertEqual(self.client.get(BASE).status_code, 401)

    def test_expired_jwt(self):
        token = AccessToken.for_user(self.a)
        token.set_exp(lifetime=timedelta(seconds=-1))
        self.client.credentials(HTTP_AUTHORIZATION='Bearer ' + str(token))
        self.assertEqual(self.client.get(BASE).status_code, 401)

    def test_inactive_account_rejected(self):
        self.a.is_active = False
        self.a.save()
        self.assertEqual(self.client.get(BASE).status_code, 401)

    def test_staff_account_rejected(self):
        self.a.is_staff = True
        self.a.save()
        self.assertEqual(self.client.get(BASE).status_code, 403)

    def test_superuser_rejected(self):
        self.a.is_superuser = True
        self.a.save()
        self.assertEqual(self.client.get(BASE).status_code, 403)

    def test_doctor_profile_account_rejected(self):
        from apps.doctors.models import DoctorProfile
        DoctorProfile.objects.create(user=self.a, full_name='Synthetic Doctor', phone='9876543210',
            email='synthetic@example.invalid', bams_registration_number='SYNTHETIC-123',
            specialization='Test', experience=1, clinic_name='Synthetic', consultation_fee=0)
        self.assertEqual(self.client.get(BASE).status_code, 403)

    def test_hospital_staff_account_rejected(self):
        from apps.community_care.models import Hospital, HospitalMembership
        hospital = Hospital.objects.create(name='Synthetic hospital', address='Synthetic', city='Synthetic',
                                           state='Synthetic', postal_code='123456')
        HospitalMembership.objects.create(hospital=hospital, user=self.a, role='STAFF')
        self.assertEqual(self.client.get(BASE).status_code, 403)

    def test_patient_without_optional_profile_is_eligible(self):
        from apps.agentic_reports.models import PatientProfile
        self.assertFalse(PatientProfile.objects.filter(user=self.a).exists())
        self.assertEqual(self.upload().status_code, 202)

    def test_forged_owner_rejected(self):
        for field in ('owner', 'owner_id', 'patient_id', 'user'):
            self.assertEqual(self.upload(**{field: self.b.pk}).status_code, 400)
        self.assert_no_uploads()

    @override_settings(MEDICAL_DOCUMENTS_ENABLED=False)
    def test_disabled_before_body_parsing(self):
        with patch('apps.medical_documents.parsers.PrivateMultipartParser.parse', side_effect=AssertionError('parsed')):
            self.assertEqual(self.upload().status_code, 503)
        self.assertFalse(self.root.exists())

    def test_private_root_required(self):
        with override_settings(MEDICAL_DOCUMENT_PRIVATE_ROOT=''):
            self.assertEqual(self.client.get(BASE).status_code, 503)

    def test_png_accepted(self):
        self.assertEqual(self.upload().status_code, 202)

    def test_jpeg_accepted(self):
        self.assertEqual(self.upload(image_bytes('JPEG'), 'report.jpeg', 'image/jpeg').status_code, 202)

    def test_pdf_accepted(self):
        response = self.upload(pdf_bytes(2), 'report.pdf', 'application/pdf')
        self.assertEqual(response.status_code, 202, response.content)
        self.assertEqual(response.data['file']['page_count'], 2)

    def test_octet_stream_allowed_after_content_validation(self):
        self.assertEqual(self.upload(mime='application/octet-stream').status_code, 202)

    def test_empty_rejected(self):
        self.assertEqual(self.upload(b'').status_code, 400)
        self.assert_no_uploads()

    def test_unsupported_format(self):
        self.assertEqual(self.upload(b'hello', 'report.txt', 'text/plain').status_code, 415)
        self.assert_no_uploads()

    def test_false_extension(self):
        self.assertEqual(self.upload(b'hello', 'report.pdf', 'application/pdf').status_code, 415)
        self.assert_no_uploads()

    def test_mime_mismatch(self):
        self.assertEqual(self.upload(mime='application/pdf').status_code, 415)
        self.assert_no_uploads()

    def test_corrupt_signature_bearing_image(self):
        self.assertEqual(self.upload(b'\x89PNG\r\n\x1a\ncorrupted').status_code, 400)
        self.assert_no_uploads()

    def test_corrupt_pdf(self):
        self.assertEqual(self.upload(b'%PDF-1.7\nbroken', 'bad.pdf', 'application/pdf').status_code, 400)
        self.assert_no_uploads()

    def test_encrypted_pdf_rejected(self):
        self.assertEqual(self.upload(pdf_bytes(encrypted=True), 'private.pdf', 'application/pdf').status_code, 400)
        self.assert_no_uploads()

    def test_pdf_page_limit(self):
        self.assertEqual(self.upload(pdf_bytes(21), 'long.pdf', 'application/pdf').status_code, 400)
        self.assert_no_uploads()

    def test_oversized_document_and_spool_cleanup(self):
        self.assertEqual(self.upload(self.content + b'0' * MAX_BYTES).status_code, 413)
        self.assert_no_uploads()

    def test_oversized_request_before_spooling(self):
        response = self.upload(b'0' * (MAX_BYTES + 1024 * 1024))
        self.assertEqual(response.status_code, 413)
        self.assert_no_uploads()

    def test_failed_validation_closes_disk_spool(self):
        self.assertEqual(self.upload(b'\x89PNG\r\n\x1a\n' + b'0' * 1200000).status_code, 400)
        self.assert_no_uploads()

    def test_multiple_files_rejected_and_cleaned(self):
        response = self.client.post(BASE, {'file': [SimpleUploadedFile('a.png', self.content, 'image/png'),
            SimpleUploadedFile('b.png', self.content, 'image/png')]}, format='multipart', HTTP_IDEMPOTENCY_KEY=str(self.key))
        self.assertEqual(response.status_code, 400)
        self.assert_no_uploads()

    def test_required_idempotency_header(self):
        self.assertEqual(self.client.post(BASE, {}, format='multipart').status_code, 400)
        self.assert_no_uploads()

    def test_filename_is_safe_and_storage_key_opaque(self):
        response = self.upload(name='C:\\private\\patient-name.png')
        self.assertEqual(response.status_code, 202)
        doc = MedicalDocument.objects.get()
        self.assertEqual(doc.original_name, 'patient-name.png')
        self.assertNotIn('patient', doc.original.name)
        self.assertNotIn(doc.original.name, json.dumps(response.data))
        self.assertNotIn('owner', response.data)

    def test_identical_retry_and_resolution(self):
        first, second = self.upload(), self.upload()
        self.assertEqual(second.status_code, 202)
        self.assertEqual(first.data['id'], second.data['id'])
        self.assertEqual(MedicalDocument.objects.count(), 1)
        self.assertEqual(len(self.blobs()), 1)
        self.assertEqual(self.client.get(BASE + f'uploads/{self.key}/').data['id'], first.data['id'])

    def test_key_conflict_content(self):
        self.document()
        self.assertEqual(self.upload(image_bytes(color='black')).status_code, 409)
        self.assertEqual(len(self.blobs()), 1)

    def test_key_conflict_metadata(self):
        self.document()
        self.assertEqual(self.upload(title='Different').status_code, 409)

    def test_idempotency_key_owner_scoped(self):
        first = self.document()
        response = self.upload(client=self.other)
        self.assertEqual(response.status_code, 202)
        self.assertNotEqual(str(first.pk), response.data['id'])
        self.assertEqual(MedicalDocument.objects.count(), 2)

    def test_metadata_updates_with_revision(self):
        doc = self.document()
        path = BASE + str(doc.pk) + '/'
        response = self.client.patch(path, {'expected_revision': 1, 'title': 'New title', 'patient_reported_date': '2026-01-01',
            'provider': 'Synthetic', 'notes': 'Synthetic notes', 'document_type': 'lab_report'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['revision'], 2)
        self.assertEqual(response.data['patient_reported_date'], '2026-01-01')
        self.assertEqual(self.client.patch(path, {'expected_revision': 1, 'title': 'Stale'}, format='json').status_code, 409)

    def test_metadata_rejects_ownership_status_and_extraction(self):
        doc = self.document()
        for field in ('owner', 'status', 'original', 'verified', 'extraction', 'extracted_json'):
            response = self.client.patch(BASE + str(doc.pk) + '/', {'expected_revision': 1, field: 'forged'}, format='json')
            self.assertEqual(response.status_code, 400)

    def test_metadata_requires_revision_and_valid_date(self):
        doc = self.document()
        path = BASE + str(doc.pk) + '/'
        for body in ({'title': 'x'}, {'expected_revision': 1}, {'expected_revision': 1, 'patient_reported_date': 'not-a-date'}):
            self.assertEqual(self.client.patch(path, body, format='json').status_code, 400)

    def test_deletion_revokes_and_retry_cannot_recreate(self):
        doc = self.document()
        path = BASE + str(doc.pk) + '/'
        self.assertEqual(self.client.delete(path).status_code, 202)
        self.assertEqual(self.client.delete(path).status_code, 202)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get(path + 'content/').status_code, 404)
        self.assertEqual(self.client.get(BASE).data['results'], [])
        self.assertEqual(self.client.get(BASE + f'uploads/{self.key}/').status_code, 410)
        self.assertEqual(self.upload().status_code, 410)
        self.assertEqual(len(self.blobs()), 1)  # retention gate preserves original
        self.assertEqual(MedicalDocument.objects.count(), 1)

    def test_database_failure_cleans_original_and_binding(self):
        with patch('apps.medical_documents.services.UploadIdempotencyBinding.objects.create', side_effect=IntegrityError('synthetic')):
            response = self.upload()
        self.assertEqual(response.status_code, 500)
        self.assertNotIn('synthetic', response.content.decode())
        self.assert_no_uploads()
        self.assertFalse(UploadIdempotencyBinding.objects.exists())

    def test_partial_file_failure_cleans_original(self):
        with patch('apps.medical_documents.storage.os.fsync', side_effect=OSError('synthetic')):
            self.assertEqual(self.upload().status_code, 500)
        self.assert_no_uploads()

    def test_missing_original_safe_response(self):
        doc = self.document()
        private_storage.delete(doc.original.name)
        response = self.client.get(BASE + str(doc.pk) + '/content/')
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(str(self.root), response.content.decode())

    def test_pagination_bounds(self):
        for query in ('?limit=0', '?limit=101', '?offset=-1', '?limit=wrong'):
            self.assertEqual(self.client.get(BASE + query).status_code, 400)

    def test_json_body_limit(self):
        doc = self.document()
        response = self.client.patch(BASE + str(doc.pk) + '/', {'expected_revision': 1, 'notes': 'x' * 9000}, format='json')
        self.assertEqual(response.status_code, 413)

    def test_decoder_unavailable_safe_error_and_cleanup(self):
        with patch('apps.medical_documents.validators.subprocess.Popen', side_effect=OSError('secret path')):
            response = self.upload()
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('secret path', response.content.decode())
        self.assert_no_uploads()

    def test_decoder_timeout_reaped_and_cleaned(self):
        import subprocess
        from unittest.mock import Mock
        process = Mock(pid=123456)
        process.communicate.side_effect = [subprocess.TimeoutExpired('decoder', 15), (b'', b'')]
        with patch('apps.medical_documents.validators.subprocess.Popen', return_value=process), \
                patch('apps.medical_documents.validators.subprocess.run') as kill:
            response = self.upload()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['error']['code'], 'validation_timeout')
        self.assertEqual(process.communicate.call_count, 2)
        if os.name == 'nt':
            self.assertEqual(kill.call_args.args[0], ['taskkill', '/PID', '123456', '/T', '/F'])
        else:
            process.kill.assert_called_once()
        self.assert_no_uploads()


class PrivateStorageAndLifecycleTests(StorageFixture, TestCase):
    def test_no_public_url(self):
        doc = self.document()
        with self.assertRaises(NotImplementedError):
            _ = doc.original.url
        self.assertFalse(Path(settings.MEDIA_ROOT).exists())
        self.assertEqual(self.client.get('/media/' + doc.original.name).status_code, 404)

    @override_settings(DEBUG=True, ROOT_URLCONF='apps.medical_documents.tests.debug_urls')
    def test_debug_media_cannot_serve_private_original(self):
        doc = self.document()
        self.assertEqual(APIClient().get('/media/' + doc.original.name).status_code, 404)
        self.assertEqual(APIClient().get(BASE + str(doc.pk) + '/content/').status_code, 401)

    def test_rejects_public_storage_and_relative_path(self):
        for root in (str(settings.MEDIA_ROOT), str(Path(settings.MEDIA_ROOT) / 'private'),
                     str(Path(settings.BASE_DIR) / 'reports' / 'private'), 'relative'):
            with self.subTest(root=root), override_settings(MEDICAL_DOCUMENT_PRIVATE_ROOT=root):
                with self.assertRaises(ImproperlyConfigured):
                    private_root()

    def test_refuses_unmarked_preexisting_directory(self):
        self.root.mkdir()
        file = self.root / 'existing.txt'
        file.write_text('preserve', encoding='utf8')
        with self.assertRaises(ImproperlyConfigured):
            initialize_root()
        self.assertEqual(file.read_text(encoding='utf8'), 'preserve')

    def test_path_traversal_and_collision(self):
        doc = self.document()
        for key in ('../outside.pdf', 'objects/aa/../../outside.pdf', '/absolute.pdf'):
            with self.assertRaises(SuspiciousFileOperation):
                private_storage.path(key)
        with self.assertRaises(SuspiciousFileOperation):
            private_storage.save(doc.original.name, ContentFile(b'do not overwrite'))
        self.assertEqual(Path(doc.original.path).read_bytes(), self.content)

    def test_purge_disabled_and_default_command_dry_run(self):
        doc = self.document()
        self.client.delete(BASE + str(doc.pk) + '/')
        with self.assertRaises(DocumentError):
            reconcile(execute=True)
        from io import StringIO
        text = StringIO()
        call_command('purge_medical_documents', stdout=text)
        self.assertTrue(json.loads(text.getvalue())['dry_run'])
        self.assertEqual(len(self.blobs()), 1)

    @override_settings(MEDICAL_DOCUMENT_PURGE_ENABLED=True, MEDICAL_DOCUMENT_RETENTION_SECONDS=0,
                       MEDICAL_DOCUMENT_ORPHAN_GRACE_SECONDS=0)
    def test_synthetic_purge_scrubs_retains_revoked_binding(self):
        response = self.upload(document_type='lab_report', notes='synthetic notes', provider='synthetic provider')
        self.assertEqual(response.status_code, 202)
        doc = MedicalDocument.objects.get(pk=response.data['id'])
        self.client.delete(BASE + str(doc.pk) + '/')
        result = reconcile(execute=True)
        self.assertEqual(result['purged_documents'], 1)
        doc.refresh_from_db()
        self.assertFalse(doc.original.name)
        self.assertIsNotNone(doc.purged_at)
        self.assertEqual(doc.original_name, '')
        self.assertEqual(doc.content_sha256, '')
        self.assertEqual(doc.document_type, 'unknown')
        self.assertEqual(doc.notes, '')
        self.assertEqual(doc.provider, '')
        self.assertEqual(self.blobs(), [])
        self.assertTrue(UploadIdempotencyBinding.objects.get().revoked_at)
        self.assertEqual(self.upload(document_type='lab_report', notes='synthetic notes', provider='synthetic provider').status_code, 410)

    @override_settings(MEDICAL_DOCUMENT_PURGE_ENABLED=True, MEDICAL_DOCUMENT_RETENTION_SECONDS=3600)
    def test_retention_window_preserves_recent_original(self):
        doc = self.document()
        self.client.delete(BASE + str(doc.pk) + '/')
        self.assertEqual(reconcile(execute=True)['purged_documents'], 0)
        self.assertEqual(len(self.blobs()), 1)

    @override_settings(MEDICAL_DOCUMENT_PURGE_ENABLED=True, MEDICAL_DOCUMENT_RETENTION_SECONDS=0,
                       MEDICAL_DOCUMENT_ORPHAN_GRACE_SECONDS=0)
    def test_reconciliation_only_removes_managed_unreferenced_blobs(self):
        doc = self.document()
        orphan = private_storage.save(new_key('png'), ContentFile(self.content))
        unrelated = self.root / 'leave-existing.txt'
        unrelated.write_text('keep', encoding='utf8')
        dry = reconcile()
        self.assertEqual(dry['orphan_files'], 1)
        self.assertTrue(private_storage.exists(orphan))
        result = reconcile(execute=True)
        self.assertEqual(result['purged_orphans'], 1)
        self.assertTrue(private_storage.exists(doc.original.name))
        self.assertEqual(unrelated.read_text(encoding='utf8'), 'keep')

    def test_reconciliation_reports_missing_original(self):
        doc = self.document()
        private_storage.delete(doc.original.name)
        self.assertEqual(reconcile()['missing_originals'], 1)

    @override_settings(MEDICAL_DOCUMENT_PURGE_ENABLED=True, MEDICAL_DOCUMENT_RETENTION_SECONDS=0)
    def test_purge_failure_is_retryable(self):
        doc = self.document()
        self.client.delete(BASE + str(doc.pk) + '/')
        with patch.object(private_storage, 'delete', side_effect=OSError('synthetic')):
            self.assertEqual(reconcile(execute=True)['failures'], 1)
        self.assertEqual(reconcile(execute=True)['purged_documents'], 1)

    def test_database_document_constraints(self):
        doc = self.document()
        for change in ({'status': 'invented'}, {'size_bytes': 0}, {'size_bytes': MAX_BYTES + 1}, {'page_count': 0},
                       {'page_count': 21}, {'revision': 0}, {'verified': True}, {'mime_type': 'text/plain'},
                       {'status': 'deletion_requested'}, {'original': ''}):
            with self.subTest(change=change), self.assertRaises(IntegrityError), transaction.atomic():
                MedicalDocument.objects.filter(pk=doc.pk).update(**change)

    def test_database_binding_and_attempt_uniqueness(self):
        doc = self.document()
        with self.assertRaises(IntegrityError), transaction.atomic():
            UploadIdempotencyBinding.objects.create(owner=self.a, key=self.key, document=doc, fingerprint='x' * 64)
        DocumentProcessingAttempt.objects.create(document=doc, number=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            DocumentProcessingAttempt.objects.create(document=doc, number=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            DocumentProcessingAttempt.objects.create(document=doc, number=0)

    def test_owner_and_review_model_invariants(self):
        doc = self.document()
        doc.owner = self.b
        with self.assertRaises(ValidationError):
            doc.save()
        doc.refresh_from_db()
        with self.assertRaises(ValidationError):
            DocumentReview.objects.create(document=doc, actor=self.b, extraction_version=1, document_revision=1)
        review = DocumentReview.objects.create(document=doc, actor=self.a, extraction_version=1, document_revision=1)
        with self.assertRaises(ValidationError):
            review.save()


class ConcurrentIdempotencyTests(StorageFixture, TransactionTestCase):
    def concurrent_uploads(self, different=False):
        barrier = Barrier(2)
        a_id = self.a.pk
        key = self.key

        def request(index):
            connections.close_all()
            try:
                user = get_user_model().objects.get(pk=a_id)
                client = client_for(user)
                content = image_bytes(color='black' if different and index else 'white')
                barrier.wait(timeout=20)
                response = client.post(BASE, {'file': SimpleUploadedFile('report.png', content, 'image/png')},
                                       format='multipart', HTTP_IDEMPOTENCY_KEY=str(key))
                return response.status_code, response.data
            finally:
                connections.close_all()
        # Initialize the namespace before racing two actual PostgreSQL transactions.
        initialize_root()
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(request, range(2)))

    def test_concurrent_identical_retries_create_one_record_and_blob(self):
        results = self.concurrent_uploads()
        self.assertEqual([r[0] for r in results], [202, 202], results)
        self.assertEqual(results[0][1]['id'], results[1][1]['id'])
        self.assertEqual(MedicalDocument.objects.count(), 1)
        self.assertEqual(UploadIdempotencyBinding.objects.count(), 1)
        self.assertEqual(len(self.blobs()), 1)

    def test_concurrent_conflicting_retries_create_one_record_and_blob(self):
        results = self.concurrent_uploads(different=True)
        self.assertEqual(sorted(r[0] for r in results), [202, 409], results)
        self.assertEqual(MedicalDocument.objects.count(), 1)
        self.assertEqual(len(self.blobs()), 1)
