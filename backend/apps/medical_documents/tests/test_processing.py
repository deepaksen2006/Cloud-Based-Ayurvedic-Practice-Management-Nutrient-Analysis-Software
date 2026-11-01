from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
import secrets
from threading import Barrier
from unittest.mock import Mock, patch
from uuid import uuid4

from django.core.management import call_command, CommandError
from django.db import connections, connection, IntegrityError, transaction
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from .test_api import StorageFixture, BASE
from .test_ocr_client import response_value, encoded
from ..errors import DocumentError
from ..models import MedicalDocument, DocumentProcessingAttempt, DocumentRetryBinding
from ..ocr_client import OCRFailure, configuration
from ..ocr_contracts import validate_result
from ..processing import claim_next, finish, recover_expired, process_one, retry_eligible
from ..services import request_deletion, update_metadata


class ProcessingTests(StorageFixture, TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(override_settings(VEDOCR_ENABLED=True, VEDOCR_SERVICE_TOKEN=secrets.token_urlsafe(40)))
        self.cfg = configuration()

    def fake_client(self, *, payload=None, failure=None, callback=None):
        client = Mock()
        self.source = None
        def extract(source, **kwargs):
            self.assertFalse(connection.in_atomic_block)
            self.source = source
            if callback:
                callback()
            if failure:
                raise failure
            return encoded(response_value() if payload is None else payload)
        client.extract.side_effect = extract
        return client

    def due(self, document):
        MedicalDocument.objects.filter(pk=document.pk).update(next_attempt_at=timezone.now() - timedelta(seconds=1))

    def exhaust_automatic(self, document):
        for _ in range(3):
            self.due(document)
            process_one(client=self.fake_client(failure=OCRFailure('ocr_unavailable', True)))
        document.refresh_from_db()

    def retry(self, document, key=None, revision=None, client=None):
        document.refresh_from_db()
        return (client or self.client).post(BASE + str(document.pk) + '/retry/',
            {'expected_revision': document.revision if revision is None else revision}, format='json',
            HTTP_IDEMPOTENCY_KEY=str(key or uuid4()))

    def test_success_claim_persist_and_release_resources(self):
        doc = self.document()
        payload = response_value(warnings=['Unverified source.'])
        payload['fields'] = {'patient_name': 'Avery Example', 'report_date': '2026-06-12'}
        result = process_one(client=self.fake_client(payload=payload))
        self.assertTrue(result['saved'])
        self.assertTrue(self.source.closed)
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'completed_with_warnings')
        self.assertEqual(doc.extracted_json['fields'], payload['fields'])
        self.assertEqual(doc.extraction_version, 1)
        self.assertEqual(doc.attempt_count, 1)
        self.assertIsNone(doc.attempt_token)
        self.assertIsNone(doc.lease_expires_at)
        self.assertFalse(doc.verified)
        self.assertTrue(doc.review_required)
        attempt = DocumentProcessingAttempt.objects.get()
        self.assertEqual(attempt.status, 'completed')
        self.assertEqual(attempt.contract_version, 'vedocr-phase2-v1')
        self.assertIsNotNone(attempt.finished_at)
        self.assertEqual(doc.original.read(), self.content)
        doc.original.close()

    def test_clean_success_state_supported(self):
        doc = self.document()
        process_one(client=self.fake_client())
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'completed')

    def test_blank_result_distinct_from_service_failure(self):
        doc = self.document()
        process_one(client=self.fake_client(payload=response_value(text='')))
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'no_readable_text')
        self.assertEqual(doc.failure_code, '')
        self.assertFalse(retry_eligible(doc))

    def test_malformed_result_not_retried(self):
        doc = self.document()
        client = Mock()
        client.extract.return_value = b'{bad JSON'
        process_one(client=client)
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'failed')
        self.assertEqual(doc.failure_code, 'ocr_invalid_response')
        self.assertFalse(doc.failure_retryable)
        response = self.client.get(BASE + str(doc.pk) + '/content/')
        self.assertEqual(b''.join(response.streaming_content), self.content)

    def test_connection_timeout_overload_backoff_and_limit(self):
        doc = self.document()
        for number, code in enumerate(('ocr_unavailable', 'ocr_timeout', 'ocr_overloaded'), 1):
            self.due(doc)
            before = timezone.now()
            process_one(client=self.fake_client(failure=OCRFailure(code, True)))
            doc.refresh_from_db()
            self.assertEqual(doc.attempt_count, number)
            self.assertEqual(doc.failure_code, code)
            if number < 3:
                self.assertEqual(doc.status, 'queued')
                self.assertGreaterEqual(doc.next_attempt_at, before + timedelta(seconds=5 * 2 ** (number - 1)))
                self.assertFalse(process_one(client=self.fake_client())['claimed'])
            else:
                self.assertEqual(doc.status, 'failed')
                self.assertIsNone(doc.next_attempt_at)
                self.assertTrue(retry_eligible(doc))

    def test_document_rejection_not_automatically_retried(self):
        doc = self.document()
        process_one(client=self.fake_client(failure=OCRFailure('ocr_document_rejected')))
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'failed')
        self.assertEqual(doc.attempt_count, 1)
        self.assertFalse(process_one(client=self.fake_client())['claimed'])
        self.assertEqual(self.retry(doc).status_code, 409)

    def test_auth_failure_is_terminal_and_original_remains(self):
        doc = self.document()
        process_one(client=self.fake_client(failure=OCRFailure('ocr_authentication_failed')))
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'failed')
        self.assertFalse(doc.failure_retryable)
        self.assertEqual(len(self.blobs()), 1)

    def test_disabled_processing_does_not_claim(self):
        self.document()
        with override_settings(VEDOCR_ENABLED=False), self.assertRaises(OCRFailure):
            process_one(client=self.fake_client())
        self.assertFalse(DocumentProcessingAttempt.objects.exists())

    def test_cannot_hold_outer_transaction_during_http(self):
        self.document()
        with transaction.atomic(), self.assertRaises(DocumentError):
            process_one(client=self.fake_client())
        self.assertFalse(DocumentProcessingAttempt.objects.exists())

    def test_engine_failure_requeues_without_invented_extraction(self):
        doc = self.document()
        value = response_value(text='')
        value['pages'][0]['status'] = 'setup_required'
        process_one(client=self.fake_client(payload=value))
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'queued')
        self.assertEqual(doc.failure_code, 'ocr_engine_unavailable')
        self.assertEqual(doc.extracted_json, {})

    def test_crash_expired_lease_recovery_has_backoff(self):
        doc = self.document()
        claim = claim_next(self.cfg)
        MedicalDocument.objects.filter(pk=doc.pk).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(recover_expired(self.cfg), 1)
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'queued')
        self.assertEqual(doc.failure_code, 'worker_lease_expired')
        self.assertGreater(doc.next_attempt_at, timezone.now())
        attempt = DocumentProcessingAttempt.objects.get(pk=claim.token)
        self.assertEqual(attempt.status, 'failed')
        self.assertIsNotNone(attempt.finished_at)
        self.assertEqual(recover_expired(self.cfg), 0)

    def test_unexpired_lease_not_reclaimed(self):
        doc = self.document()
        claim_next(self.cfg)
        self.assertEqual(recover_expired(self.cfg), 0)
        self.assertIsNone(claim_next(self.cfg))
        doc.refresh_from_db()
        self.assertEqual(doc.attempt_count, 1)

    def test_stale_expired_result_fenced_from_new_attempt(self):
        doc = self.document()
        old = claim_next(self.cfg)
        MedicalDocument.objects.filter(pk=doc.pk).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
        recover_expired(self.cfg)
        self.due(doc)
        current = claim_next(self.cfg)
        result = validate_result(encoded(response_value()), page_count=1)
        self.assertFalse(finish(old, config=self.cfg, result=result))
        self.assertTrue(finish(current, config=self.cfg, result=result))
        self.assertFalse(finish(old, config=self.cfg, failure=OCRFailure('ocr_timeout', True)))
        doc.refresh_from_db()
        self.assertEqual(doc.extraction_version, 1)
        self.assertEqual(doc.attempt_count, 2)

    def test_result_after_lease_expiry_cannot_commit_even_before_recovery(self):
        doc = self.document()
        claim = claim_next(self.cfg)
        MedicalDocument.objects.filter(pk=doc.pk).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
        self.assertFalse(finish(claim, config=self.cfg, result=validate_result(encoded(response_value()), page_count=1)))
        doc.refresh_from_db()
        self.assertEqual(doc.extracted_json, {})

    def test_deletion_during_http_cancels_attempt_and_discards_late_result(self):
        doc = self.document()
        result = process_one(client=self.fake_client(callback=lambda: request_deletion(self.a, doc.pk)))
        self.assertFalse(result['saved'])
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'deletion_requested')
        self.assertEqual(doc.extracted_json, {})
        self.assertEqual(DocumentProcessingAttempt.objects.get().status, 'cancelled')
        self.assertEqual(self.client.get(BASE + str(doc.pk) + '/content/').status_code, 404)
        self.assertEqual(len(self.blobs()), 1)

    def test_deletion_before_claim_never_calls_service(self):
        doc = self.document()
        request_deletion(self.a, doc.pk)
        client = self.fake_client()
        self.assertFalse(process_one(client=client)['claimed'])
        client.extract.assert_not_called()

    def test_metadata_revision_during_http_discards_and_requeues(self):
        doc = self.document()
        def edit():
            doc.refresh_from_db()
            update_metadata(self.a, doc.pk, {'expected_revision': doc.revision, 'title': 'Changed'})
        process_one(client=self.fake_client(callback=edit))
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'queued')
        self.assertEqual(doc.failure_code, 'document_changed')
        self.assertEqual(doc.title, 'Changed')
        self.assertEqual(doc.extracted_json, {})

    def test_missing_original_retryable_without_erasing_record(self):
        doc = self.document()
        from ..storage import private_storage
        private_storage.delete(doc.original.name)  # this test's fresh synthetic object only
        process_one(client=self.fake_client())
        doc.refresh_from_db()
        self.assertEqual(doc.failure_code, 'original_unavailable')
        self.assertTrue(doc.original.name)

    def test_integrity_failure_never_sends_or_erases_original(self):
        doc = self.document()
        with open(doc.original.path, 'wb') as output:
            output.write(b'synthetic alteration')
        client = self.fake_client()
        process_one(client=client)
        client.extract.assert_not_called()
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'failed')
        self.assertEqual(doc.failure_code, 'original_integrity_error')
        self.assertEqual(len(self.blobs()), 1)

    def test_repeat_finish_does_not_duplicate_extraction(self):
        doc = self.document()
        claim = claim_next(self.cfg)
        result = validate_result(encoded(response_value()), page_count=1)
        self.assertTrue(finish(claim, config=self.cfg, result=result))
        self.assertFalse(finish(claim, config=self.cfg, result=result))
        doc.refresh_from_db()
        self.assertEqual(doc.extraction_version, 1)

    def test_retry_idempotent_owner_scoped_and_original_unchanged(self):
        doc = self.document()
        self.exhaust_automatic(doc)
        revision, key = doc.revision, uuid4()
        first = self.retry(doc, key, revision)
        second = self.retry(doc, key, revision)
        self.assertEqual(first.status_code, 202)
        self.assertEqual(second.status_code, 202)
        self.assertEqual(first.data['revision'], second.data['revision'])
        self.assertEqual(DocumentRetryBinding.objects.count(), 1)
        self.assertEqual(MedicalDocument.objects.count(), 1)
        self.assertEqual(len(self.blobs()), 1)
        process_one(client=self.fake_client())
        self.assertEqual(self.retry(doc, key, revision).status_code, 200)

    def test_manual_retry_lifetime_budget_finite(self):
        doc = self.document()
        self.exhaust_automatic(doc)
        for number in (4, 5):
            self.assertEqual(self.retry(doc).status_code, 202)
            process_one(client=self.fake_client(failure=OCRFailure('ocr_timeout', True)))
            doc.refresh_from_db()
            self.assertEqual(doc.status, 'failed')
            self.assertEqual(doc.attempt_count, number)
        self.assertFalse(retry_eligible(doc))
        self.assertEqual(self.retry(doc).status_code, 409)
        self.assertEqual(DocumentProcessingAttempt.objects.count(), 5)

    def test_retry_stale_revision_active_and_conflicting_key(self):
        doc = self.document()
        self.assertEqual(self.retry(doc).status_code, 409)
        self.exhaust_automatic(doc)
        revision, key = doc.revision, uuid4()
        self.assertEqual(self.retry(doc, revision=revision - 1).status_code, 409)
        self.assertEqual(self.retry(doc, key, revision).status_code, 202)
        self.assertEqual(self.retry(doc, key, revision + 1).status_code, 409)

    def test_retry_missing_key_and_unknown_fields(self):
        doc = self.document()
        path = BASE + str(doc.pk) + '/retry/'
        self.assertEqual(self.client.post(path, {'expected_revision': 1}, format='json').status_code, 400)
        self.assertEqual(self.client.post(path, {'expected_revision': 1, 'owner': self.b.pk}, format='json',
                                         HTTP_IDEMPOTENCY_KEY=str(uuid4())).status_code, 400)

    def test_retry_foreign_and_nonexistent_are_indistinguishable(self):
        doc = self.document()
        errors = []
        for pk in (doc.pk, uuid4()):
            response = self.other.post(BASE + str(pk) + '/retry/', {'expected_revision': 1}, format='json',
                                       HTTP_IDEMPOTENCY_KEY=str(uuid4()))
            self.assertEqual(response.status_code, 404)
            errors.append(response.data['error'])
        self.assertEqual(*errors)
        from rest_framework.test import APIClient
        self.assertEqual(APIClient().post(BASE + str(doc.pk) + '/retry/').status_code, 401)

    def test_retry_deleted_record_never_restored(self):
        doc = self.document()
        self.exhaust_automatic(doc)
        key, revision = uuid4(), doc.revision
        self.assertEqual(self.retry(doc, key, revision).status_code, 202)
        request_deletion(self.a, doc.pk)
        self.assertEqual(self.retry(doc, key, revision).status_code, 404)
        self.assertFalse(process_one(client=self.fake_client())['claimed'])

    def test_processing_detail_additions_and_foreign_denial(self):
        doc = self.document()
        process_one(client=self.fake_client())
        response = self.client.get(BASE + str(doc.pk) + '/')
        self.assertTrue(response.data['processing_enabled'])
        self.assertEqual(response.data['processing']['attempt_count'], 1)
        self.assertIsNotNone(response.data['processing']['started_at'])
        self.assertIsNotNone(response.data['processing']['completed_at'])
        self.assertFalse(response.data['can_retry'])
        self.assertEqual(self.other.get(BASE + str(doc.pk) + '/').status_code, 404)

    def test_worker_once_command_empty_queue_and_disabled_startup(self):
        output = StringIO()
        call_command('process_medical_documents', once=True, stdout=output)
        self.assertIn('"claimed": false', output.getvalue())
        with override_settings(VEDOCR_ENABLED=False), self.assertRaises(CommandError):
            call_command('process_medical_documents', once=True, stdout=StringIO())

    def test_worker_unexpected_error_never_emits_source_or_sql_text(self):
        with patch('apps.medical_documents.management.commands.process_medical_documents.process_one',
                   side_effect=RuntimeError('PRIVATE SOURCE SQL')), self.assertRaises(CommandError) as error:
            call_command('process_medical_documents', once=True, stdout=StringIO())
        self.assertNotIn('PRIVATE', str(error.exception))
        self.assertNotIn('SQL', str(error.exception))

    def test_database_processing_lease_and_single_active_attempt_constraints(self):
        doc = self.document()
        with self.assertRaises(IntegrityError), transaction.atomic():
            MedicalDocument.objects.filter(pk=doc.pk).update(status='processing')
        with self.assertRaises(IntegrityError), transaction.atomic():
            MedicalDocument.objects.filter(pk=doc.pk).update(attempt_token=uuid4())
        DocumentProcessingAttempt.objects.create(document=doc, number=1, status='processing')
        with self.assertRaises(IntegrityError), transaction.atomic():
            DocumentProcessingAttempt.objects.create(document=doc, number=2, status='processing')

    def test_two_postgresql_workers_claim_one_active_attempt(self):
        doc = self.document()
        barrier = Barrier(2)
        def worker(_):
            connections.close_all()
            try:
                barrier.wait(timeout=20)
                return claim_next(self.cfg)
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(worker, range(2)))
        self.assertEqual(sum(result is not None for result in results), 1)
        self.assertEqual(DocumentProcessingAttempt.objects.filter(status='processing').count(), 1)
        doc.refresh_from_db()
        self.assertEqual(doc.attempt_count, 1)

    def test_skip_locked_does_not_wait_for_other_worker(self):
        doc = self.document()
        def worker():
            connections.close_all()
            try:
                return claim_next(self.cfg)
            finally:
                connections.close_all()
        with transaction.atomic():
            MedicalDocument.objects.select_for_update().get(pk=doc.pk)
            with ThreadPoolExecutor(max_workers=1) as pool:
                self.assertIsNone(pool.submit(worker).result(timeout=10))

    def test_changed_role_excluded_from_queue(self):
        self.document()
        self.a.is_staff = True
        self.a.save()
        self.assertIsNone(claim_next(self.cfg))
