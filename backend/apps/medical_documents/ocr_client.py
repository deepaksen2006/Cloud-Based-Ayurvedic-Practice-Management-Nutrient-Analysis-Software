"""Bounded, fixed-origin service client. No patient JWTs or application logging."""
import asyncio
from dataclasses import dataclass
import math
from urllib.parse import urlsplit

from django.conf import settings
import httpx


MESSAGES = {
    'ocr_configuration_error': 'Private OCR processing is not configured.',
    'ocr_authentication_failed': 'The private OCR service rejected its service credentials.',
    'ocr_document_rejected': 'The OCR service could not accept this document.',
    'ocr_timeout': 'The OCR service exceeded its processing time limit.',
    'ocr_unavailable': 'The private OCR service is temporarily unavailable.',
    'ocr_overloaded': 'The private OCR service is busy.',
    'ocr_engine_unavailable': 'The configured OCR engine is unavailable.',
    'ocr_service_error': 'The private OCR service could not complete processing.',
    'ocr_invalid_response': 'The OCR response did not match the supported contract.',
    'ocr_response_too_large': 'The OCR response exceeded its size limit.',
    'ocr_redirect_rejected': 'The private OCR service returned an unexpected redirect.',
    'original_unavailable': 'The original is temporarily unavailable for processing.',
    'original_integrity_error': 'The stored original failed its integrity check.',
    'worker_lease_expired': 'The previous processing lease expired.',
    'document_changed': 'The document changed during processing.',
    'ocr_internal_error': 'Document processing could not be completed.',
}


class OCRFailure(Exception):
    def __init__(self, code, retryable=False):
        self.code, self.retryable = code, retryable
        super().__init__(MESSAGES[code])


@dataclass(frozen=True, repr=False)
class OCRConfiguration:
    url: str
    token: str
    connect: float
    read: float
    total: float
    max_response: int
    lease: int
    auto_attempts: int
    max_attempts: int
    retry_base: int


def configuration():
    try:
        if not settings.MEDICAL_DOCUMENTS_ENABLED or not settings.VEDOCR_ENABLED:
            raise ValueError()
        value = settings.VEDOCR_SERVICE_URL
        url = urlsplit(value)
        if (url.scheme != 'http' or url.hostname not in ('127.0.0.1', '::1') or
                url.username or url.password or url.query or url.fragment or url.path not in ('', '/') or
                not 1 <= (url.port or 80) <= 65535 or url.port == 0):
            raise ValueError()
        token = settings.VEDOCR_SERVICE_TOKEN
        if not isinstance(token, str) or not 32 <= len(token) <= 256 or not token.isascii() or any(c.isspace() for c in token):
            raise ValueError()
        connect, read, total = settings.VEDOCR_CONNECT_TIMEOUT, settings.VEDOCR_READ_TIMEOUT, settings.VEDOCR_TOTAL_TIMEOUT
        if any(type(n) not in (float, int) or not math.isfinite(n) for n in (connect, read, total)):
            raise ValueError()
        if not (0 < connect <= 10 and 0 < read <= total <= 600 and connect <= total):
            raise ValueError()
        limit, lease = settings.VEDOCR_MAX_RESPONSE_BYTES, settings.MEDICAL_DOCUMENT_LEASE_SECONDS
        auto, maximum, base = settings.MEDICAL_DOCUMENT_AUTO_ATTEMPTS, settings.MEDICAL_DOCUMENT_MAX_ATTEMPTS, settings.MEDICAL_DOCUMENT_RETRY_BASE_SECONDS
        if any(type(n) is not int for n in (limit, lease, auto, maximum, base)):
            raise ValueError()
        if not (1 <= limit <= 4194304 and total + 30 <= lease <= 900 and 1 <= auto <= maximum <= 10 and 1 <= base <= 300):
            raise ValueError()
        return OCRConfiguration(value.rstrip('/') + '/api/v1/ocr', token, connect, read, total,
                                limit, lease, auto, maximum, base)
    except (ValueError, TypeError, AttributeError):
        raise OCRFailure('ocr_configuration_error') from None


class OCRClient:
    def __init__(self, config=None, *, transport=None):
        self.config = config or configuration()
        self.transport = transport

    async def _extract(self, source, *, mime_type, extension, document_type, request_id):
        cfg = self.config
        try:
            async with asyncio.timeout(cfg.total):
                async with httpx.AsyncClient(transport=self.transport, trust_env=False, follow_redirects=False,
                        timeout=httpx.Timeout(connect=cfg.connect, read=cfg.read, write=cfg.read, pool=cfg.connect)) as client:
                    headers = {'Authorization': 'Bearer ' + cfg.token, 'X-Request-ID': str(request_id),
                               'Accept': 'application/json', 'Accept-Encoding': 'identity'}
                    async with client.stream('POST', cfg.url, headers=headers,
                            files={'file': (f'{request_id}.{extension}', source, mime_type)},
                            data={'document_type': document_type}) as response:
                        status = response.status_code
                        if 300 <= status < 400:
                            raise OCRFailure('ocr_redirect_rejected')
                        if status in (401, 403):
                            raise OCRFailure('ocr_authentication_failed')
                        if status in (400, 413, 415, 422):
                            raise OCRFailure('ocr_document_rejected')
                        if status in (408, 504):
                            raise OCRFailure('ocr_timeout', True)
                        if status == 429:
                            raise OCRFailure('ocr_overloaded', True)
                        if status not in (200, 503):
                            raise OCRFailure('ocr_service_error' if status >= 500 else 'ocr_invalid_response', status >= 500)
                        # Refuse compression so compressed expansion cannot evade the byte cap.
                        if response.headers.get('content-encoding', 'identity').lower() != 'identity':
                            raise OCRFailure('ocr_unavailable', True) if status == 503 else OCRFailure('ocr_invalid_response')
                        if response.headers.get('content-type', '').split(';')[0].strip().lower() != 'application/json':
                            raise OCRFailure('ocr_unavailable', True) if status == 503 else OCRFailure('ocr_invalid_response')
                        limit = min(cfg.max_response, 8192) if status == 503 else cfg.max_response
                        if 'content-length' in response.headers:
                            try:
                                size = int(response.headers['content-length'])
                            except ValueError:
                                raise (OCRFailure('ocr_unavailable', True) if status == 503 else OCRFailure('ocr_invalid_response')) from None
                            if size < 0 or size > limit:
                                raise OCRFailure('ocr_unavailable', True) if status == 503 else OCRFailure('ocr_response_too_large')
                        body = bytearray()
                        async for part in response.aiter_raw():
                            if len(body) + len(part) > limit:
                                raise OCRFailure('ocr_unavailable', True) if status == 503 else OCRFailure('ocr_response_too_large')
                            body.extend(part)
                        if status == 503:
                            # Recognize only the actual Phase 2 fixed messages; never persist its body.
                            import json
                            try:
                                detail = json.loads(body).get('detail')
                            except (ValueError, AttributeError):
                                detail = None
                            if detail == 'OCR engine is unavailable.':
                                raise OCRFailure('ocr_engine_unavailable', True)
                            if detail == 'Service authentication is not configured.':
                                raise OCRFailure('ocr_configuration_error')
                            if detail == 'OCR service is busy.':
                                raise OCRFailure('ocr_overloaded', True)
                            raise OCRFailure('ocr_unavailable', True)
                        return bytes(body)
        except (TimeoutError, httpx.TimeoutException):
            raise OCRFailure('ocr_timeout', True) from None
        except httpx.RequestError:
            raise OCRFailure('ocr_unavailable', True) from None

    def extract(self, source, **kwargs):
        return asyncio.run(self._extract(source, **kwargs))
