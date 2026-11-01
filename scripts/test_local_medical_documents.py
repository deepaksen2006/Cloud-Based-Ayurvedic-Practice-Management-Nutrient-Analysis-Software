"""Loopback HTTP readiness regressions; no Django/models, DB or real secrets."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import secrets
import threading
import unittest
import urllib.error

from run_local_medical_documents import check_ocr_ready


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


if __name__ == '__main__':
    unittest.main()
