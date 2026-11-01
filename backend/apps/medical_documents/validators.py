import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys

from .errors import DocumentError

MAX_BYTES = 10485760
FORMATS = {'pdf': ('application/pdf', b'%PDF-'), 'png': ('image/png', b'\x89PNG\r\n\x1a\n'),
           'jpg': ('image/jpeg', b'\xff\xd8\xff'), 'jpeg': ('image/jpeg', b'\xff\xd8\xff')}
DOCUMENT_TYPES = ('auto', 'lab_report', 'medical_report', 'prescription', 'discharge_summary',
                  'admission_record', 'radiology_report', 'medical_bill', 'medical_certificate', 'unknown')


def validate_upload(upload):
    name = PurePosixPath(str(upload.name or '').replace('\\', '/')).name
    name = ''.join(c for c in name if c.isprintable())[:180]
    extension = name.rsplit('.', 1)[-1].lower()
    if not name or extension not in FORMATS:
        raise DocumentError('unsupported_format', 'Use a PDF, JPEG or PNG document.', 415)
    parts, count = [], 0
    for part in upload.chunks(65536):
        count += len(part)
        if count > MAX_BYTES:
            raise DocumentError('file_too_large', 'Choose a document of 10 MiB or less.', 413)
        parts.append(part)
    content = b''.join(parts)
    mime, magic = FORMATS[extension]
    if not content:
        raise DocumentError('empty_file', 'The document is empty.')
    if not content.startswith(magic) or upload.content_type not in (None, '', 'application/octet-stream', mime):
        raise DocumentError('content_mismatch', 'The document content does not match its format.', 415)
    extension = 'jpg' if extension == 'jpeg' else extension
    # Only OS/runtime values reach the decoder, never application credentials.
    allowed = {'SYSTEMROOT', 'WINDIR', 'PATH', 'TEMP', 'TMP', 'LOCALAPPDATA', 'APPDATA',
               'USERPROFILE', 'PROGRAMFILES', 'PROGRAMFILES(X86)', 'PROGRAMDATA', 'COMSPEC', 'LANG'}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    env.update(PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
    kwargs = {'creationflags': 0x08000000} if os.name == 'nt' else {}
    try:
        process = subprocess.Popen([sys.executable, '-B', '-m', 'apps.medical_documents.content_validation', extension],
                                   cwd=Path(__file__).resolve().parents[2], env=env, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **kwargs)
        try:
            output, _ = process.communicate(content, timeout=15)
        except subprocess.TimeoutExpired:
            # Windows venv launchers may have a child interpreter. Terminate only
            # this owned decoder tree, then reap it before responding.
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)
            else:
                process.kill()
            process.communicate()
            raise DocumentError('validation_timeout', 'The document could not be validated within its processing limit.') from None
        info = json.loads(output) if process.returncode == 0 and len(output) < 4096 else {}
    except (OSError, ValueError):
        raise DocumentError('validation_unavailable', 'Document validation is temporarily unavailable.', 503) from None
    if info.get('mime_type') != mime or not 1 <= info.get('page_count', 0) <= 20:
        raise DocumentError('invalid_document', 'The document is corrupt, encrypted, unsupported or exceeds processing limits.')
    return {'content': content, 'original_name': name, 'extension': extension, 'mime_type': mime,
            'size_bytes': count, 'page_count': info['page_count'], 'content_sha256': hashlib.sha256(content).hexdigest()}
