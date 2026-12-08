from pathlib import PurePosixPath
from uuid import UUID, uuid4

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import FileResponse
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from rest_framework.exceptions import APIException
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from apps.authentication.authentication import SessionJWTAuthentication as JWTAuthentication

from .errors import DocumentError
from .models import MedicalDocument, UploadIdempotencyBinding
from .parsers import PrivateMultipartParser, MetadataJSONParser
from .permissions import IsPatientAccount
from .serializers import UploadSerializer, MetadataSerializer, RetrySerializer, document_data
from .services import upload_document, owned_document, update_metadata, request_deletion
from .storage import private_root, private_storage
from .validators import validate_upload, MAX_BYTES


@method_decorator(sensitive_post_parameters('__ALL__'), name='dispatch')
class DocumentAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, IsPatientAccount]
    renderer_classes = [JSONRenderer]
    parser_classes = [MetadataJSONParser]

    def initial(self, request, *args, **kwargs):
        self.request_id = str(uuid4())
        super().initial(request, *args, **kwargs)
        if not settings.MEDICAL_DOCUMENTS_ENABLED:
            raise DocumentError('documents_disabled', 'Medical document storage is not enabled.', 503)
        private_root()
        length = request.META.get('CONTENT_LENGTH')
        if length:
            try:
                length = int(length)
            except ValueError:
                raise DocumentError('invalid_request', 'Invalid request size.') from None
            if length < 0 or length > MAX_BYTES+1024*1024:
                raise DocumentError('request_too_large', 'Request exceeds its size limit.', 413)

    def dispatch(self, request, *args, **kwargs):
        try:
            return super().dispatch(request, *args, **kwargs)
        finally:
            handler = getattr(request, '_medical_upload_handler', None)
            if handler:
                for handle in handler.handles:
                    handle.close()

    def handle_exception(self, exc):
        if isinstance(exc, DocumentError):
            code, message, status = exc.document_code, str(exc.detail), exc.status_code
        elif isinstance(exc, ImproperlyConfigured):
            code, message, status = 'configuration_unavailable', 'Private document storage is unavailable.', 503
        elif isinstance(exc, APIException):
            status = exc.status_code
            code = {400:'invalid_request',401:'unauthorized',403:'forbidden',404:'not_found',405:'method_not_allowed',415:'unsupported_format',429:'rate_limited'}.get(status,'invalid_request')
            message = 'Document request could not be completed.'
        else:
            code, message, status = 'internal_error', 'Document request could not be completed.', 500
        headers = {'WWW-Authenticate':'Bearer realm="api"'} if status == 401 else {}
        return Response({'error':{'code':code,'message':message}, 'request_id':getattr(self,'request_id',None)}, status=status, headers=headers)

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'private, no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        response['Content-Security-Policy'] = "default-src 'none'; sandbox"
        response['X-Request-ID'] = getattr(self, 'request_id', '')
        return response


class DocumentListUploadView(DocumentAPIView):
    parser_classes = [PrivateMultipartParser]

    def get(self, request):
        try:
            offset = int(request.query_params.get('offset', 0))
            limit = int(request.query_params.get('limit', 20))
        except ValueError:
            raise DocumentError('invalid_request', 'Invalid pagination parameters.') from None
        if offset < 0 or not 1 <= limit <= 100:
            raise DocumentError('invalid_request', 'Invalid pagination parameters.')
        rows = list(MedicalDocument.objects.filter(owner=request.user, deletion_requested_at__isnull=True).order_by('-uploaded_at','-id')[offset:offset+limit+1])
        return Response({'results':[document_data(row,detail=False) for row in rows[:limit]],
                         'next_offset':offset+limit if len(rows)>limit else None})

    def post(self, request):
        try:
            key = UUID(request.headers.get('Idempotency-Key',''))
        except (ValueError, AttributeError):
            raise DocumentError('idempotency_key_required', 'Supply a valid Idempotency-Key UUID.') from None
        payload = request.data
        if any(len(payload.getlist(name)) != 1 for name in payload):
            raise DocumentError('invalid_request', 'Repeated request fields are unsupported.')
        serializer = UploadSerializer(data=payload)
        serializer.is_valid(raise_exception=True)
        values = dict(serializer.validated_data)
        upload = values.pop('file')
        validated = validate_upload(upload)
        values.setdefault('title', PurePosixPath(validated['original_name']).stem[:180] or 'Medical document')
        document, created = upload_document(request.user,key,validated,values)
        response = Response(document_data(document), status=202 if created or document.status in ('queued','processing') else 200)
        response['Location'] = f'/api/medical-documents/{document.pk}/'
        return response


class DocumentDetailView(DocumentAPIView):
    def get(self, request, pk):
        return Response(document_data(owned_document(request.user,pk)))

    def patch(self, request, pk):
        serializer = MetadataSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(document_data(update_metadata(request.user,pk,dict(serializer.validated_data))))

    def delete(self, request, pk):
        document = request_deletion(request.user,pk)
        return Response({'id':str(document.pk),'status':'deletion_requested','purge_pending':document.purged_at is None}, status=202)


class DocumentContentView(DocumentAPIView):
    def get(self, request, pk):
        document = owned_document(request.user,pk)
        try:
            source = private_storage.open(document.original.name,'rb')
        except (FileNotFoundError, OSError):
            raise DocumentError('original_unavailable','The original document is temporarily unavailable.',503) from None
        try:
            owned_document(request.user,pk)  # deletion/session race before handing off bytes
            return FileResponse(source,content_type=document.mime_type,filename=document.original_name,
                                as_attachment=request.query_params.get('download') == '1')
        except BaseException:
            source.close()
            raise


class UploadResolutionView(DocumentAPIView):
    def get(self, request, key):
        binding = UploadIdempotencyBinding.objects.filter(owner=request.user, key=key, document__owner=request.user).select_related('document').first()
        if not binding:
            raise DocumentError('not_found','Document not found.',404)
        if binding.revoked_at or binding.document.deletion_requested_at:
            raise DocumentError('upload_deleted','This upload was deleted; its idempotency key cannot be reused.',410)
        return Response(document_data(binding.document))


class DocumentRetryView(DocumentAPIView):
    def post(self, request, pk):
        from .ocr_client import OCRFailure
        from .processing import request_retry
        try:
            key = UUID(request.headers.get('Idempotency-Key', ''))
        except (ValueError, AttributeError):
            raise DocumentError('idempotency_key_required', 'Supply a valid Idempotency-Key UUID.') from None
        serializer = RetrySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            document, created = request_retry(request.user, pk, key, serializer.validated_data['expected_revision'])
        except OCRFailure:
            raise DocumentError('processing_unavailable', 'Document processing is not enabled or configured.', 503) from None
        return Response(document_data(document), status=202 if created or document.status in ('queued', 'processing') else 200)
