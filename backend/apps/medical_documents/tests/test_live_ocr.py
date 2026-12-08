"""Synthetic API -> real PostgreSQL -> independent worker -> real private FastAPI."""
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.request
from uuid import uuid4

from django.test import TransactionTestCase, override_settings
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen import canvas

from .test_api import StorageFixture, BASE
from ..models import MedicalDocument, DocumentProcessingAttempt


class LiveOCRTests(StorageFixture, TransactionTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ocr_root = Path(os.environ.get('VEDOCR_TEST_SOURCE', r'C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr'))
        interpreter = Path(os.environ.get('VEDOCR_TEST_PYTHON', str(cls.ocr_root / '.venv/Scripts/python.exe')))
        tesseract = Path(os.environ.get('VEDOCR_TEST_TESSERACT', r'C:\Program Files\Tesseract-OCR\tesseract.exe'))
        if not interpreter.is_file() or not tesseract.is_file():
            raise RuntimeError('Real OCR smoke prerequisites unavailable; no install or anonymous fallback.')
        cls.token = secrets.token_urlsafe(40)
        cls.logroot = Path(os.environ['MEDDOC_ISOLATED_ROOT']) / 'live-ocr'
        cls.logroot.mkdir(exist_ok=False)
        cls.loghandle = (cls.logroot / 'service.log').open('wb')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            cls.port = sock.getsockname()[1]
        cls.url = f'http://127.0.0.1:{cls.port}'
        allowed = {'SYSTEMROOT', 'WINDIR', 'PATH', 'TEMP', 'TMP', 'LOCALAPPDATA', 'APPDATA',
                   'USERPROFILE', 'PROGRAMFILES', 'PROGRAMFILES(X86)', 'PROGRAMDATA', 'COMSPEC'}
        env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
        env.update(VEDOCR_SERVICE_TOKEN=cls.token, TESSERACT_CMD=str(tesseract), PADDLE_ENABLED='false',
                   VEDOCR_ENABLE_DOCS='false', MAX_UPLOAD_MB='10', MAX_PDF_PAGES='20',
                   OCR_TIMEOUT_SECONDS='60', UPLOAD_TIMEOUT_SECONDS='30',
                   PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        cls.process = subprocess.Popen([str(interpreter), '-B', '-m', 'uvicorn', 'main:app', '--host', '127.0.0.1',
            '--port', str(cls.port), '--no-access-log', '--no-proxy-headers', '--log-level', 'critical'],
            cwd=cls.ocr_root, env=env, stdout=cls.loghandle, stderr=cls.loghandle, creationflags=flags)
        cls.addClassCleanup(cls.stop_service)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        # Bound cold startup separately from OCR request deadlines on CI hosts.
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            try:
                request = urllib.request.Request(cls.url + '/ready', headers={'Authorization': 'Bearer ' + cls.token})
                with opener.open(request, timeout=2) as response:
                    if response.status == 200:
                        return
            except OSError:
                pass
            if cls.process.poll() is not None:
                break
            time.sleep(0.1)
        raise RuntimeError('Real private OCR service did not become ready; inspect owned synthetic service log.')

    @classmethod
    def stop_service(cls):
        if cls.process.poll() is None:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(cls.process.pid), '/T', '/F'],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=10)
            else:
                cls.process.terminate()
        cls.process.wait(timeout=10)
        cls.loghandle.close()
        text = (cls.logroot / 'service.log').read_text(encoding='utf8', errors='replace')
        if cls.token in text or 'Avery Example' in text or 'sensitive-display' in text:
            raise AssertionError('Sensitive fixture or service token was logged.')
        (cls.logroot / 'shutdown.json').write_text(json.dumps({'stopped': True, 'port': cls.port,
            'secrets_or_source_logged': False}), encoding='utf8')

    def setUp(self):
        super().setUp()
        self.enterContext(override_settings(VEDOCR_ENABLED=True, VEDOCR_SERVICE_URL=self.url,
                                            VEDOCR_SERVICE_TOKEN=self.token))

    def run_worker(self, *, token=None, service_url=None):
        env = dict(os.environ, MEDDOC_WORKER_TEST_DATABASE='1', MEDDOC_WORKER_PRIVATE_ROOT=str(self.root),
                   VEDOCR_ENABLED='true', VEDOCR_SERVICE_URL=service_url or self.url, VEDOCR_SERVICE_TOKEN=token or self.token,
                   PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
        log = self.logroot / ('worker-' + uuid4().hex + '.log')
        with log.open('wb') as output:
            child = subprocess.run([sys.executable, '-B', 'manage.py', 'process_medical_documents', '--once'],
                cwd=Path(__file__).resolve().parents[3], env=env, stdout=output, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=120)
        text = log.read_text(encoding='utf8')
        self.assertEqual(child.returncode, 0, text)
        self.assertNotIn(self.token, text)
        self.assertNotIn('Avery Example', text)
        return text

    def assert_success(self, response, content, engine):
        self.assertEqual(response.status_code, 202, response.content)
        doc = MedicalDocument.objects.get(pk=response.data['id'])
        self.assertEqual(doc.status, 'queued')
        started = time.monotonic()
        self.run_worker()
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'completed_with_warnings', doc.failure_code)
        self.assertFalse(doc.verified)
        self.assertTrue(doc.review_required)
        self.assertIn('Avery Example', doc.extracted_json['raw_text'])
        self.assertEqual(doc.extracted_json['fields'].get('report_date'), '2026-06-12')
        self.assertEqual(doc.extracted_json['pages'][0]['engine'], engine)
        self.assertEqual(DocumentProcessingAttempt.objects.get(document=doc).status, 'completed')
        detail = self.client.get(BASE + str(doc.pk) + '/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data['extraction_version'], 1)
        self.assertEqual(self.other.get(BASE + str(doc.pk) + '/').status_code, 404)
        original = self.client.get(BASE + str(doc.pk) + '/content/')
        self.assertEqual(b''.join(original.streaming_content), content)
        evidence = {'synthetic': True, 'original_bytes_preserved': True, 'status': doc.status,
                    'engine': engine, 'elapsed_seconds': round(time.monotonic() - started, 3),
                    'independent_worker_exit_code': 0, 'foreign_detail_status': 404}
        (self.logroot / (engine + '.json')).write_text(json.dumps(evidence, indent=2), encoding='utf8')

    def test_real_embedded_pdf_independent_worker(self):
        output = BytesIO()
        pdf = canvas.Canvas(output)
        for index, text in enumerate(('Patient Name: Avery Example', 'Hospital: Synthetic Test Laboratory',
                                      'Report Date: 12/06/2026', 'Synthetic Phase Four report')):
            pdf.drawString(60, 760 - index * 30, text)
        pdf.save()
        content = output.getvalue()
        response = self.upload(content, 'sensitive-display.pdf', 'application/pdf')
        self.assert_success(response, content, 'pymupdf_embedded_text')

    def test_real_tesseract_png_independent_worker(self):
        image = Image.new('RGB', (1600, 500), 'white')
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype(r'C:\Windows\Fonts\arial.ttf', 40)
        for index, text in enumerate(('Patient Name: Avery Example', 'Hospital: Synthetic Test Laboratory',
                                      'Report Date: 12/06/2026', 'Synthetic Phase Four report')):
            draw.text((50, 40 + index * 90), text, fill='black', font=font)
        output = BytesIO()
        image.save(output, 'PNG')
        image.close()
        content = output.getvalue()
        response = self.upload(content, 'sensitive-display.png', 'image/png')
        self.assert_success(response, content, 'tesseract')

    def test_real_invalid_service_credentials_fail_without_erasing_original(self):
        doc = self.document()
        self.run_worker(token=secrets.token_urlsafe(40))
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'failed')
        self.assertEqual(doc.failure_code, 'ocr_authentication_failed')
        self.assertFalse(doc.failure_retryable)
        response = self.client.get(BASE + str(doc.pk) + '/content/')
        self.assertEqual(b''.join(response.streaming_content), self.content)

    def test_real_blank_image_is_no_readable_text(self):
        output = BytesIO()
        with Image.new('RGB', (800, 300), 'white') as image:
            image.save(output, 'PNG')
        response = self.upload(output.getvalue())
        self.assertEqual(response.status_code, 202)
        self.run_worker()
        doc = MedicalDocument.objects.get(pk=response.data['id'])
        self.assertEqual(doc.status, 'no_readable_text', doc.failure_code)
        self.assertEqual(doc.extracted_json['fields'], {})
        self.assertEqual(doc.extracted_json['raw_text'], '')
        self.assertTrue(doc.ocr_warnings)

    def test_real_connection_refusal_requeues_and_preserves_original(self):
        doc = self.document()
        # A bound, non-listening owned socket guarantees no other service is called.
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            url = f'http://127.0.0.1:{sock.getsockname()[1]}'
            self.run_worker(service_url=url)
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'queued')
        self.assertEqual(doc.failure_code, 'ocr_unavailable')
        self.assertIsNotNone(doc.next_attempt_at)
        response = self.client.get(BASE + str(doc.pk) + '/content/')
        self.assertEqual(b''.join(response.streaming_content), self.content)
