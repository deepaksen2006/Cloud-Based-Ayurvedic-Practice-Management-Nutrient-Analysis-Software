"""Decoder subprocess, never OCR: no Django, database, logging or disk persistence."""
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO
import json
import os
import sys
import warnings


def inspect(content, extension):
    if extension == 'pdf':
        from pypdf import PdfReader
        reader = PdfReader(BytesIO(content), strict=True)
        try:
            if reader.is_encrypted or not 1 <= len(reader.pages) <= 20:
                raise ValueError()
            root = reader.trailer['/Root']
            if '/OpenAction' in root or '/AA' in root or '/EmbeddedFiles' in (root.get('/Names') or {}):
                raise ValueError()
            for page in reader.pages:
                if not (0 < float(page.mediabox.width) <= 10000 and 0 < float(page.mediabox.height) <= 10000) or '/AA' in page:
                    raise ValueError()
            return {'page_count': len(reader.pages), 'mime_type': 'application/pdf'}
        finally:
            reader.close()
    from PIL import Image
    with warnings.catch_warnings():
        warnings.simplefilter('error', Image.DecompressionBombWarning)
        with Image.open(BytesIO(content)) as image:
            expected = 'PNG' if extension == 'png' else 'JPEG'
            if image.format != expected or image.width * image.height > 25000000 or getattr(image, 'n_frames', 1) != 1:
                raise ValueError()
            image.verify()
        with Image.open(BytesIO(content)) as image:
            image.load()
    return {'page_count': 1, 'mime_type': 'image/png' if extension == 'png' else 'image/jpeg'}


def main():
    content = sys.stdin.buffer.read(10485761)
    with open(os.devnull, 'w') as sink, redirect_stdout(sink), redirect_stderr(sink):
        try:
            if not 1 <= len(content) <= 10485760 or sys.argv[1] not in {'pdf', 'png', 'jpg'}:
                raise ValueError()
            result = inspect(content, sys.argv[1])
        except Exception:
            result = {'error': 'invalid_document'}
    sys.stdout.write(json.dumps(result))


if __name__ == '__main__':
    main()
