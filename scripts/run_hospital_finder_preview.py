"""Loopback development server: no ORM/database access, no authentication routes."""
import os
from pathlib import Path
import sys
from socketserver import ThreadingMixIn
from wsgiref.simple_server import make_server,WSGIServer
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'backend'),str(root/'scripts')]
os.environ['DJANGO_SETTINGS_MODULE']='hospital_finder_preview_settings'
from django.core.wsgi import get_wsgi_application

class ThreadedServer(ThreadingMixIn,WSGIServer):
    daemon_threads=True

if __name__=='__main__':
    with make_server('127.0.0.1',8011,get_wsgi_application(),server_class=ThreadedServer) as server:
        print('Public discovery preview on loopback port 8011; database access disabled.',flush=True)
        server.serve_forever()
