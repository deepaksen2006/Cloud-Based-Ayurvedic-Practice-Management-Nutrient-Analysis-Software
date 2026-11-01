"""Loopback HTTP readiness regressions; no Django/models, DB or real secrets."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import secrets
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import Mock, MagicMock, patch
import urllib.error

from run_local_medical_documents import check_ocr_ready, configure_settings_module, cleanup_owned_runtime


class ReadinessServer:
    def __init__(self, *, status=200, location=None):
        self.requests = []
        requests = self.requests

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append((self.path, self.headers.get('Authorization')))
                self.send_response(status)
                if location is not None:
                    self.send_header('Location', location)
                self.send_header('Content-Length', '0')
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = 'http://127.0.0.1:' + str(self.server.server_port)
        self.thread = threading.Thread(target=self.server.serve_forever,
            kwargs={'poll_interval': .01}, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


class LocalMedicalDocumentReadinessTests(unittest.TestCase):
    def test_direct_readiness_accepts_both_base_url_forms_with_private_bearer(self):
        token = secrets.token_urlsafe(40)
        with ReadinessServer() as server:
            self.assertTrue(check_ocr_ready(server.url, token))
            self.assertTrue(check_ocr_ready(server.url + '/', token))
            self.assertEqual([('/ready', 'Bearer ' + token)] * 2, server.requests)

    def test_cross_origin_redirects_never_forward_the_service_credential(self):
        token = secrets.token_urlsafe(40)
        with ReadinessServer() as destination:
            for status in (301, 302, 303, 307, 308):
                with self.subTest(status=status):
                    with ReadinessServer(status=status,
                            location=destination.url + '/receive') as source:
                        with self.assertRaises(urllib.error.HTTPError) as raised:
                            check_ocr_ready(source.url, token)
                        self.assertEqual(status, raised.exception.code)
                        self.assertEqual([('/ready', 'Bearer ' + token)], source.requests)
                    self.assertEqual([], destination.requests)


class LocalMedicalDocumentLifecycleTests(unittest.TestCase):
    def test_only_normal_settings_module_is_accepted(self):
        for initial in ({}, {'DJANGO_SETTINGS_MODULE':'vedaahar_backend.settings'}):
            configure_settings_module(initial)
            self.assertEqual('vedaahar_backend.settings', initial['DJANGO_SETTINGS_MODULE'])
        foreign = {'DJANGO_SETTINGS_MODULE':'other.settings'}
        with self.assertRaises(RuntimeError): configure_settings_module(foreign)
        self.assertEqual('other.settings', foreign['DJANGO_SETTINGS_MODULE'])

    def test_shutdown_errors_do_not_skip_other_children_logs_or_lock(self):
        first, second = Mock(pid=101), Mock(pid=102)
        first.poll.return_value = None
        first.wait.side_effect = [subprocess.TimeoutExpired('owned child',20), 0]
        second.poll.return_value = 0
        logs, lock, report = [Mock(), Mock()], Mock(), {}
        with TemporaryDirectory() as directory, patch('run_local_medical_documents.subprocess.run', side_effect=OSError('synthetic shutdown failure')):
            cleanup_owned_runtime([first, second], logs, lock, report, Path(directory))
            self.assertTrue((Path(directory)/'services-final.json').is_file())
        second.wait.assert_called_once_with(timeout=20)
        first.kill.assert_called_once()
        self.assertEqual(2, first.wait.call_count)
        for log in logs: log.close.assert_called_once()
        lock.release.assert_called_once()
        self.assertIn('OSError', report['cleanup_error_types'])
        self.assertIn('TimeoutExpired', report['cleanup_error_types'])
        self.assertFalse(report['owned_children_stopped'])

    def test_final_report_write_failure_still_releases_lock(self):
        log, lock, out = Mock(), Mock(), MagicMock()
        (out / 'services-final.json').write_text.side_effect = OSError('synthetic report failure')
        with self.assertRaises(OSError): cleanup_owned_runtime([], [log], lock, {}, out)
        log.close.assert_called_once()
        lock.release.assert_called_once()


if __name__ == '__main__':
    unittest.main()
