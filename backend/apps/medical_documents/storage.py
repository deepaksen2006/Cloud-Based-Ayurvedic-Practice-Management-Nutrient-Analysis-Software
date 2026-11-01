"""Private, opaque-key storage. No URLs, public media fallback or patient filenames."""
import os
from pathlib import Path
import re
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, SuspiciousFileOperation
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible

KEY = re.compile(r'objects/[0-9a-f]{2}/[0-9a-f]{32}\.(?:pdf|jpg|png)\Z')
MARKER = '.vedamrit-medical-documents'
MARKER_VALUE = 'VedAmrit medical_documents private storage v1\n'


def private_root():
    raw = getattr(settings, 'MEDICAL_DOCUMENT_PRIVATE_ROOT', '')
    if not raw or not Path(raw).is_absolute():
        raise ImproperlyConfigured('An absolute private document root is required.')
    root = Path(raw).resolve()
    blocked = [settings.MEDIA_ROOT, getattr(settings, 'STATIC_ROOT', None),
               Path(settings.BASE_DIR) / 'reports', Path(settings.BASE_DIR) / 'tmp_agent_engine_reports',
               os.getenv('AGENT_ENGINE_REPORT_DIR')]
    for value in filter(None, blocked):
        other = Path(value).resolve()
        if root == other or root in other.parents or other in root.parents:
            raise ImproperlyConfigured('Private document storage overlaps a public/report directory.')
    if root.exists() and any(root.iterdir()):
        marker = root / MARKER
        if marker.is_symlink() or not marker.is_file() or marker.read_text(encoding='utf8') != MARKER_VALUE:
            raise ImproperlyConfigured('Refusing to adopt a nonempty unmarked private directory.')
    return root


def initialize_root():
    root = private_root()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    marker = root / MARKER
    try:
        with marker.open('x', encoding='utf8') as output:
            output.write(MARKER_VALUE)
    except FileExistsError:
        if marker.read_text(encoding='utf8') != MARKER_VALUE:
            raise ImproperlyConfigured('Invalid private document namespace.')
    return root


def new_key(extension):
    token = uuid4().hex
    return f'objects/{token[:2]}/{token}.{extension}'


@deconstructible
class PrivateDocumentStorage(FileSystemStorage):
    def __init__(self):
        super().__init__(file_permissions_mode=0o600, directory_permissions_mode=0o700)

    @property
    def base_location(self):
        return str(private_root())

    @property
    def location(self):
        return str(private_root())

    def path(self, name):
        if not KEY.fullmatch(str(name)):
            raise SuspiciousFileOperation('Invalid private document key.')
        root = private_root()
        path = root / name
        if any(p.is_symlink() for p in (path, *path.parents) if p != root.parent):
            raise SuspiciousFileOperation('Symlinks are not permitted in private document storage.')
        if root not in path.resolve().parents:
            raise SuspiciousFileOperation('Invalid private document path.')
        return str(path)

    def url(self, name):
        raise NotImplementedError('Medical documents have no public URL.')

    def get_available_name(self, name, max_length=None):
        if self.exists(name):
            raise SuspiciousFileOperation('Private key collision.')
        return name

    def _save(self, name, content):
        initialize_root()
        path = Path(self.path(name))
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        created = False
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600)
            created = True
            with os.fdopen(fd, 'wb') as output:
                total = 0
                for chunk in content.chunks():
                    total += len(chunk)
                    if total > 10 * 1024 * 1024:
                        raise ValueError('Private document exceeds size limit.')
                    output.write(chunk)
                output.flush()
                os.fsync(output.fileno())
            return name
        except BaseException:
            if created:
                path.unlink(missing_ok=True)
            raise


private_storage = PrivateDocumentStorage()
