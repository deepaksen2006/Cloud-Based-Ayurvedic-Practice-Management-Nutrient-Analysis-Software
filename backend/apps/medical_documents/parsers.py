"""Endpoint-local body bounds and private temporary spooling, after JWT checks."""
import tempfile
from django.core.exceptions import ImproperlyConfigured
from django.core.files.uploadhandler import FileUploadHandler
from django.core.files.uploadedfile import UploadedFile
from rest_framework.parsers import MultiPartParser, JSONParser
from .errors import DocumentError
from .storage import initialize_root
from .validators import MAX_BYTES


class LimitedStream:
    def __init__(self, stream, limit):
        self.stream, self.limit, self.count = stream, limit, 0

    def read(self, size=-1):
        size = min(self.limit+1-self.count, size) if size >= 0 else self.limit+1-self.count
        result = self.stream.read(max(1, size))
        self.count += len(result)
        if self.count > self.limit:
            raise DocumentError('request_too_large', 'Request exceeds its size limit.', 413)
        return result

    def readline(self, size=-1):
        result = bytearray()
        while size < 0 or len(result) < size:
            char = self.read(1)
            result.extend(char)
            if not char or char == b'\n':
                break
        return bytes(result)

    def __iter__(self):
        return self

    def __next__(self):
        line = self.readline()
        if not line:
            raise StopIteration
        return line


class PrivateUploadHandler(FileUploadHandler):
    def __init__(self, request):
        super().__init__(request)
        self.handles, self.count, self.total = [], 0, 0

    def new_file(self, *args, **kwargs):
        super().new_file(*args, **kwargs)
        self.count += 1
        if self.count > 1:
            raise DocumentError('invalid_request', 'Upload exactly one document.')
        root = initialize_root()
        folder = root / '.incoming'
        if folder.is_symlink() or folder.resolve().parent != root:
            raise ImproperlyConfigured('Invalid private upload staging directory.')
        folder.mkdir(mode=0o700, exist_ok=True)
        self.file = tempfile.SpooledTemporaryFile(max_size=1024*1024, mode='w+b', dir=folder)
        self.handles.append(self.file)

    def receive_data_chunk(self, raw_data, start):
        self.total += len(raw_data)
        if self.total > MAX_BYTES:
            raise DocumentError('file_too_large', 'Choose a document of 10 MiB or less.', 413)
        self.file.write(raw_data)

    def file_complete(self, file_size):
        self.file.seek(0)
        return UploadedFile(self.file, self.file_name, self.content_type, file_size, self.charset)


class PrivateMultipartParser(MultiPartParser):
    def parse(self, stream, media_type=None, parser_context=None):
        request = parser_context['request']
        handler = PrivateUploadHandler(request._request)
        request._request.upload_handlers = [handler]
        request._request._medical_upload_handler = handler
        return super().parse(LimitedStream(stream, MAX_BYTES+1024*1024), media_type, parser_context)


class MetadataJSONParser(JSONParser):
    def parse(self, stream, media_type=None, parser_context=None):
        return super().parse(LimitedStream(stream, 8192), media_type, parser_context)
