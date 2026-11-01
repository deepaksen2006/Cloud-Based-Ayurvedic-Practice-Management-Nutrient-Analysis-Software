import asyncio
from copy import deepcopy
from io import BytesIO
import json
import secrets
from unittest.mock import patch
from uuid import uuid4

from django.test import SimpleTestCase, override_settings
import httpx

from ..ocr_client import OCRClient, OCRFailure, configuration
from ..ocr_contracts import validate_result


def response_value(*, text='Synthetic source text', warnings=None, pages=1):
    return {'filename': 'opaque.png', 'document_type': 'unknown', 'fields': {}, 'timeline': {},
            'lab_results': [], 'clinical_information': {}, 'medications': [], 'vitals': {}, 'diagnostic_reports': {},
            'pages': [{'page': n, 'engine': 'tesseract', 'status': 'text_extracted' if text else 'no_text_detected',
                       'text': text} for n in range(1, pages + 1)],
            'raw_text': text, 'warnings': warnings or [], 'review_required': True, 'verified': False}


def encoded(value):
    return json.dumps(value).encode('utf8')


class WireStream(httpx.AsyncByteStream):
    def __init__(self, *chunks, delay=0):
        self.chunks, self.delay, self.closed = chunks, delay, False

    async def __aiter__(self):
        for chunk in self.chunks:
            if self.delay:
                await asyncio.sleep(self.delay)
            yield chunk

    async def aclose(self):
        self.closed = True


class OCRClientTests(SimpleTestCase):
    def setUp(self):
        self.token = secrets.token_urlsafe(40)
        self.settings_override = override_settings(MEDICAL_DOCUMENTS_ENABLED=True, VEDOCR_ENABLED=True,
            VEDOCR_SERVICE_TOKEN=self.token)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.request_id = uuid4()

    def mock_client(self, *, body=None, status=200, headers=None, chunks=None):
        self.stream = WireStream(*(chunks or [encoded(response_value()) if body is None else body]))
        self.request = None
        async def handler(request):
            self.request = request
            self.sent = await request.aread()
            return httpx.Response(status, headers=headers or {'content-type': 'application/json'}, stream=self.stream)
        return OCRClient(transport=httpx.MockTransport(handler))

    def extract(self, client):
        return client.extract(BytesIO(b'synthetic-source'), mime_type='image/png', extension='png',
                              document_type='auto', request_id=self.request_id)

    def test_multipart_service_auth_and_correlation(self):
        result = self.extract(self.mock_client())
        self.assertEqual(self.request.url, 'http://127.0.0.1:8001/api/v1/ocr')
        self.assertEqual(self.request.headers['authorization'], 'Bearer ' + self.token)
        self.assertEqual(self.request.headers['x-request-id'], str(self.request_id))
        self.assertIn(f'filename="{self.request_id}.png"'.encode(), self.sent)
        self.assertIn(b'name="file"', self.sent)
        self.assertIn(b'name="document_type"', self.sent)
        self.assertIn(b'synthetic-source', self.sent)
        self.assertNotIn(b'patient-a', self.sent)
        self.assertEqual(json.loads(result)['raw_text'], 'Synthetic source text')
        self.assertTrue(self.stream.closed)

    def test_rejects_unsafe_origins_paths_and_credentials(self):
        for url in ('https://example.com', 'http://localhost:8001', 'http://127.0.0.1:8001/other',
                    'http://user:pass@127.0.0.1:8001', 'http://127.0.0.1:8001?x=1', 'http://127.0.0.1:0'):
            with self.subTest(url=url), override_settings(VEDOCR_SERVICE_URL=url), self.assertRaises(OCRFailure) as error:
                configuration()
            self.assertEqual(error.exception.code, 'ocr_configuration_error')
        for token in ('', 'short', 'a' * 31 + '\n', 'é' * 40):
            with override_settings(VEDOCR_SERVICE_TOKEN=token), self.assertRaises(OCRFailure):
                configuration()

    def test_disabled_service_fails_closed(self):
        with override_settings(VEDOCR_ENABLED=False), self.assertRaises(OCRFailure):
            configuration()

    def test_invalid_deadline_lease_attempt_bounds(self):
        for kwargs in ({'VEDOCR_TOTAL_TIMEOUT': float('nan')}, {'VEDOCR_TOTAL_TIMEOUT': 901},
                {'MEDICAL_DOCUMENT_LEASE_SECONDS': 230}, {'MEDICAL_DOCUMENT_MAX_ATTEMPTS': 11},
                {'MEDICAL_DOCUMENT_AUTO_ATTEMPTS': 6}, {'VEDOCR_MAX_RESPONSE_BYTES': 4194305}):
            with self.subTest(kwargs=kwargs), override_settings(**kwargs), self.assertRaises(OCRFailure):
                configuration()

    def test_redirect_is_rejected_and_never_followed(self):
        with self.assertRaises(OCRFailure) as error:
            self.extract(self.mock_client(status=307, headers={'location': 'https://example.com/collect'}))
        self.assertEqual(error.exception.code, 'ocr_redirect_rejected')
        self.assertTrue(self.stream.closed)

    def test_invalid_service_credentials_nonretryable(self):
        for status in (401, 403):
            with self.assertRaises(OCRFailure) as error:
                self.extract(self.mock_client(status=status, body=b'SECRET PATIENT'))
            self.assertEqual(error.exception.code, 'ocr_authentication_failed')
            self.assertFalse(error.exception.retryable)
            self.assertNotIn('SECRET', str(error.exception))

    def test_http_transient_error_mapping(self):
        for status, expected in ((408, 'ocr_timeout'), (504, 'ocr_timeout'), (429, 'ocr_overloaded'),
                                 (500, 'ocr_service_error'), (502, 'ocr_service_error'), (503, 'ocr_unavailable')):
            with self.subTest(status=status), self.assertRaises(OCRFailure) as error:
                self.extract(self.mock_client(status=status, body=b'{}'))
            self.assertEqual(error.exception.code, expected)
            self.assertTrue(error.exception.retryable)

    def test_actual_engine_unavailable_message(self):
        with self.assertRaises(OCRFailure) as error:
            self.extract(self.mock_client(status=503, body=encoded({'detail': 'OCR engine is unavailable.'})))
        self.assertEqual(error.exception.code, 'ocr_engine_unavailable')

    def test_actual_missing_service_configuration_message(self):
        with self.assertRaises(OCRFailure) as error:
            self.extract(self.mock_client(status=503, body=encoded({'detail': 'Service authentication is not configured.'})))
        self.assertEqual(error.exception.code, 'ocr_configuration_error')
        self.assertFalse(error.exception.retryable)

    def test_actual_service_busy_message_is_overload(self):
        with self.assertRaises(OCRFailure) as error:
            self.extract(self.mock_client(status=503, body=encoded({'detail': 'OCR service is busy.'})))
        self.assertEqual(error.exception.code, 'ocr_overloaded')
        self.assertTrue(error.exception.retryable)

    def test_non_json_temporary_503_still_retryable(self):
        with self.assertRaises(OCRFailure) as error:
            self.extract(self.mock_client(status=503, body=b'Temporary outage', headers={'content-type': 'text/html'}))
        self.assertEqual(error.exception.code, 'ocr_unavailable')
        self.assertTrue(error.exception.retryable)

    def test_rejected_documents_not_retried(self):
        for status in (400, 413, 415, 422):
            with self.assertRaises(OCRFailure) as error:
                self.extract(self.mock_client(status=status))
            self.assertEqual(error.exception.code, 'ocr_document_rejected')
            self.assertFalse(error.exception.retryable)

    def test_response_size_header_bound(self):
        with self.assertRaises(OCRFailure) as error:
            self.extract(self.mock_client(headers={'content-type': 'application/json', 'content-length': '4194305'}))
        self.assertEqual(error.exception.code, 'ocr_response_too_large')
        self.assertTrue(self.stream.closed)

    def test_actual_streamed_size_bound_without_length(self):
        with override_settings(VEDOCR_MAX_RESPONSE_BYTES=100), self.assertRaises(OCRFailure) as error:
            self.extract(self.mock_client(chunks=[b'x' * 60, b'x' * 60]))
        self.assertEqual(error.exception.code, 'ocr_response_too_large')
        self.assertTrue(self.stream.closed)

    def test_mime_compression_and_length_rejected(self):
        for extra in ({'content-type': 'text/html'}, {'content-encoding': 'gzip'}, {'content-length': 'bad'}):
            headers = {'content-type': 'application/json', **extra}
            with self.assertRaises(OCRFailure):
                self.extract(self.mock_client(headers=headers))

    def test_network_failure_safe(self):
        def handler(request):
            raise httpx.ConnectError('DO NOT LOG', request=request)
        with self.assertRaises(OCRFailure) as error:
            self.extract(OCRClient(transport=httpx.MockTransport(handler)))
        self.assertEqual(error.exception.code, 'ocr_unavailable')
        self.assertNotIn('DO NOT LOG', str(error.exception))

    def test_read_timeout_safe(self):
        def handler(request):
            raise httpx.ReadTimeout('PRIVATE TEXT', request=request)
        with self.assertRaises(OCRFailure) as error:
            self.extract(OCRClient(transport=httpx.MockTransport(handler)))
        self.assertEqual(error.exception.code, 'ocr_timeout')

    def test_overall_deadline_interrupts_drip_response(self):
        with override_settings(VEDOCR_TOTAL_TIMEOUT=0.05, VEDOCR_READ_TIMEOUT=0.04, VEDOCR_CONNECT_TIMEOUT=0.01):
            stream = WireStream(b'{', b'}', delay=0.04)
            transport = httpx.MockTransport(lambda request: httpx.Response(200,
                headers={'content-type': 'application/json'}, stream=stream))
            with self.assertRaises(OCRFailure) as error:
                self.extract(OCRClient(transport=transport))
            self.assertEqual(error.exception.code, 'ocr_timeout')
            self.assertTrue(stream.closed)

    def test_configuration_repr_never_contains_secret(self):
        self.assertNotIn(self.token, repr(configuration()))


class OCRContractTests(SimpleTestCase):
    def validate(self, value, pages=1):
        return validate_result(encoded(value), page_count=pages)

    def test_structured_values_and_strings_preserved_without_profile_defaults(self):
        value = response_value()
        value['fields'] = {'patient_name': 'Avery Example', 'hospital_name': 'Synthetic Lab',
                           'doctor_name': 'Fictional Clinician', 'report_date': '2026-06-12'}
        value['lab_results'] = [{'test_name': 'Synthetic test', 'result': '<0.5', 'unit': None}]
        value['medications'] = [{'medicine_name_and_instructions': 'Quoted source instruction'}]
        value['clinical_information'] = {'quoted': 'untrusted source'}
        value['vitals'] = {'source': 'reported'}
        value['diagnostic_reports'] = {'reports': []}
        mapped, status = self.validate(value)
        self.assertEqual(status, 'completed')
        self.assertEqual(mapped['fields'], value['fields'])
        self.assertEqual(mapped['lab_results'][0]['result'], '<0.5')
        self.assertIsNone(mapped['lab_results'][0]['unit'])
        self.assertEqual(mapped['medications'], value['medications'])

    def test_unverified_flags_forced(self):
        value = response_value()
        value.update(verified=True, review_required=False)
        mapped, _ = self.validate(value)
        self.assertFalse(mapped['verified'])
        self.assertTrue(mapped['review_required'])

    def test_blank_success_is_no_readable_text(self):
        mapped, status = self.validate(response_value(text=''))
        self.assertEqual(status, 'no_readable_text')
        self.assertEqual(mapped['fields'], {})

    def test_partial_pages_preserve_surviving_text(self):
        value = response_value(pages=2)
        value['pages'][1].update(status='error', text='')
        _, status = self.validate(value, pages=2)
        self.assertEqual(status, 'completed_with_warnings')

    def test_processing_warnings_classified(self):
        _, status = self.validate(response_value(warnings=['Compare with original.']))
        self.assertEqual(status, 'completed_with_warnings')

    def test_missing_dates_remain_absent(self):
        value, _ = self.validate(response_value())
        self.assertNotIn('report_date', value['fields'])

    def test_invalid_dates_remain_source_text_and_require_review(self):
        value = response_value()
        value['fields']['report_date'] = '2026-02-31'
        mapped, status = self.validate(value)
        self.assertEqual(mapped['fields']['report_date'], '2026-02-31')
        self.assertTrue(mapped['warnings'])
        self.assertEqual(status, 'completed_with_warnings')

    def test_setup_required_is_engine_failure(self):
        value = response_value(text='')
        value['pages'][0]['status'] = 'setup_required'
        with self.assertRaises(OCRFailure) as error:
            self.validate(value)
        self.assertEqual(error.exception.code, 'ocr_engine_unavailable')

    def test_all_page_errors_not_reported_as_blank_success(self):
        value = response_value(text='')
        value['pages'][0]['status'] = 'error'
        with self.assertRaises(OCRFailure) as error:
            self.validate(value)
        self.assertEqual(error.exception.code, 'ocr_service_error')

    def test_malformed_duplicate_nonfinite_and_invalid_utf8_json(self):
        for raw in (b'{broken', b'{"filename":"a","filename":"b"}', b'{"n":NaN}', b'\xff', b'[]', b'null'):
            with self.subTest(raw=raw), self.assertRaises(OCRFailure):
                validate_result(raw, page_count=1)

    def test_unknown_fields_wrong_types_and_numeric_results_rejected(self):
        for modification in ({'owner_id': 1}, {'fields': {'patient_id': 'unsupported'}}, {'raw_text': 123},
                {'lab_results': [{'test_name': 'x', 'result': 1.2}]}, {'medications': [{}]},
                {'timeline': {'date': 0}}, {'verified': 'true'}):
            with self.subTest(modification=modification), self.assertRaises(OCRFailure):
                self.validate({**response_value(), **modification})

    def test_page_count_duplicate_and_invalid_page_number_rejected(self):
        for pages in ([], [{'page': True, 'status': 'text_extracted', 'engine': 'x'}],
                      [{'page': 2, 'status': 'text_extracted', 'engine': 'x'}]):
            with self.assertRaises(OCRFailure):
                self.validate({**response_value(), 'pages': pages})
        value = response_value(pages=2)
        value['pages'][1]['page'] = 1
        with self.assertRaises(OCRFailure):
            self.validate(value, pages=2)

    def test_populated_findings_without_source_text_rejected(self):
        value = response_value(text='')
        value['fields']['patient_name'] = 'Unsubstantiated'
        with self.assertRaises(OCRFailure):
            self.validate(value)

    def test_nested_payload_and_string_bounds(self):
        value = response_value()
        nested = {}
        for _ in range(14):
            nested = {'nested': nested}
        value['vitals'] = nested
        with self.assertRaises(OCRFailure):
            self.validate(value)

    def test_postgresql_incompatible_unicode_rejected_before_persistence(self):
        for text in ('source\x00text', '\ud800', '\udfff'):
            value = response_value(text=text)
            with self.assertRaises(OCRFailure) as error:
                self.validate(value)
            self.assertEqual(error.exception.code, 'ocr_invalid_response')
        value = response_value()
        value['vitals'] = {'oversized_integer': 10 ** 1000}
        with self.assertRaises(OCRFailure):
            self.validate(value)
        value = response_value()
        value['fields']['patient_name'] = 'x' * 2001
        with self.assertRaises(OCRFailure):
            self.validate(value)
