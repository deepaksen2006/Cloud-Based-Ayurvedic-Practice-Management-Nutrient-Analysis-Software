"""Bounded credential uploads with opaque private keys and no public URLs."""
import hashlib
import io
from pathlib import Path
import re
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, SuspiciousFileOperation
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible
from rest_framework.exceptions import ValidationError, APIException

MAX_CREDENTIAL_BYTES = 5 * 1024 * 1024
KEY = re.compile(r'credentials/[0-9a-f]{32}\.(pdf|png|jpg)\Z')


class CredentialStorageUnavailable(APIException):
    status_code = 503
    default_detail = 'Private credential storage is unavailable. Contact the verification team.'


def ensure_storage_ready():
    try:
        return private_root()
    except ImproperlyConfigured as exc:
        raise CredentialStorageUnavailable() from exc


def private_root():
    raw = getattr(settings, 'DOCTOR_CREDENTIAL_PRIVATE_ROOT', '')
    if not raw or not Path(raw).is_absolute():
        raise ImproperlyConfigured('Configure an absolute private doctor credential directory.')
    root = Path(raw).resolve()
    for value in (settings.MEDIA_ROOT, getattr(settings, 'STATIC_ROOT', None)):
        if value:
            public = Path(value).resolve()
            if root == public or public in root.parents or root in public.parents:
                raise ImproperlyConfigured('Doctor credentials must be outside public media/static storage.')
    return root


@deconstructible
class DoctorCredentialStorage(FileSystemStorage):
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
            raise SuspiciousFileOperation('Invalid credential key; legacy public files require reviewed migration.')
        root = private_root()
        target = root / name
        if root not in target.resolve().parents or any(p.is_symlink() for p in (target, *target.parents)):
            raise SuspiciousFileOperation('Invalid private credential path.')
        return str(target)

    def get_available_name(self, name, max_length=None):
        if self.exists(name):
            raise SuspiciousFileOperation('Credential key collision.')
        return name

    def generate_filename(self, filename):
        # Django's default uses os.path.normpath, producing backslashes on Windows.
        # Persist the same opaque POSIX key on every supported host.
        name = str(filename).replace('\\', '/')
        if not KEY.fullmatch(name):
            raise SuspiciousFileOperation('Invalid generated credential key.')
        return name

    def url(self, name):
        raise NotImplementedError('Doctor credentials have no public URL.')


def credential_upload_to(instance, filename):
    extension = Path(filename).suffix.lower().lstrip('.')
    if extension not in {'pdf', 'png', 'jpg'}:
        raise SuspiciousFileOperation('Unsupported credential type.')
    return f'credentials/{uuid4().hex}.{extension}'


def validate_credential(upload):
    ensure_storage_ready()
    if not upload or not 0 < upload.size <= MAX_CREDENTIAL_BYTES:
        raise ValidationError('Choose a PDF, PNG or JPEG credential of at most 5 MiB.')
    data = upload.read(MAX_CREDENTIAL_BYTES + 1)
    upload.seek(0)
    if len(data) != upload.size or len(data) > MAX_CREDENTIAL_BYTES:
        raise ValidationError('Invalid credential size.')
    try:
        if data.startswith(b'%PDF-'):
            from pypdf import PdfReader
            from pypdf.generic import IndirectObject
            reader = PdfReader(io.BytesIO(data), strict=True)
            if reader.is_encrypted or not 1 <= len(reader.pages) <= 20 or b'%%EOF' not in data[-1024:]:
                raise ValueError('Unsupported PDF')
            pending, seen = [reader.trailer], set()
            count = 0
            while pending:
                item = pending.pop(); count += 1
                if count > 10000:
                    raise ValueError('PDF is too complex')
                if isinstance(item, IndirectObject):
                    identity = (item.idnum, item.generation)
                    if identity in seen:
                        continue
                    seen.add(identity); item = item.get_object()
                if isinstance(item, dict):
                    if any(key in item for key in ('/JavaScript', '/JS', '/Launch', '/EmbeddedFiles', '/OpenAction', '/AA', '/AcroForm')):
                        raise ValueError('Active PDF')
                    pending.extend(item.values())
                elif isinstance(item, (list, tuple)):
                    pending.extend(item)
            extension, mime = 'pdf', 'application/pdf'
        else:
            from PIL import Image
            with Image.open(io.BytesIO(data)) as image:
                if image.format not in {'PNG', 'JPEG'} or image.width * image.height > 16_000_000:
                    raise ValueError('Unsupported image')
                extension, mime = ('png', 'image/png') if image.format == 'PNG' else ('jpg', 'image/jpeg')
                image.verify()
    except Exception as exc:
        raise ValidationError('The credential is unreadable, encrypted, active, or not a supported PDF/image.') from exc
    upload.name = f'credential.{extension}'
    upload.content_type = mime
    upload.credential_sha256 = hashlib.sha256(data).hexdigest()
    return upload
