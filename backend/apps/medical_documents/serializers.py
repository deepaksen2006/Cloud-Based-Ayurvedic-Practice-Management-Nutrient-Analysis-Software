from rest_framework import serializers
from django.conf import settings
from .validators import DOCUMENT_TYPES


class StrictFields(serializers.Serializer):
    def to_internal_value(self, data):
        if set(data) - set(self.fields):
            raise serializers.ValidationError({'non_field_errors': ['Unsupported request fields.']})
        return super().to_internal_value(data)


class UploadSerializer(StrictFields):
    file = serializers.FileField(allow_empty_file=False)
    title = serializers.CharField(max_length=180, required=False)
    document_type = serializers.ChoiceField(choices=DOCUMENT_TYPES, default='auto')
    patient_reported_date = serializers.DateField(required=False, allow_null=True)
    provider = serializers.CharField(max_length=180, required=False, allow_blank=True, default='')
    notes = serializers.CharField(max_length=2000, required=False, allow_blank=True, default='')


class MetadataSerializer(StrictFields):
    expected_revision = serializers.IntegerField(min_value=1)
    title = serializers.CharField(max_length=180, required=False)
    document_type = serializers.ChoiceField(choices=DOCUMENT_TYPES, required=False)
    patient_reported_date = serializers.DateField(required=False, allow_null=True)
    provider = serializers.CharField(max_length=180, required=False, allow_blank=True)
    notes = serializers.CharField(max_length=2000, required=False, allow_blank=True)

    def validate(self, data):
        if len(data) == 1:
            raise serializers.ValidationError('Provide at least one metadata field.')
        return data


class RetrySerializer(StrictFields):
    expected_revision = serializers.IntegerField(min_value=1)


def document_data(document, *, detail=True):
    base = f'/api/medical-documents/{document.pk}/'
    data = {'id': str(document.pk), 'title': document.title, 'document_type': document.document_type,
            'status': document.status, 'revision': document.revision, 'uploaded_at': document.uploaded_at.isoformat(),
            'updated_at': document.updated_at.isoformat(), 'review_required': document.review_required,
            'verified': document.verified, 'processing_enabled': bool(settings.VEDOCR_ENABLED and settings.MEDICAL_DOCUMENTS_ENABLED),
            'file': {'name': document.original_name, 'mime_type': document.mime_type,
                     'size_bytes': document.size_bytes, 'page_count': document.page_count},
            'detail_url': base, 'content_url': base + 'content/'}
    if detail:
        from .processing import retry_eligible
        data.update(patient_reported_date=document.patient_reported_date.isoformat() if document.patient_reported_date else None,
                    provider=document.provider, notes=document.notes, extraction_version=document.extraction_version,
                    extraction=document.extracted_json or None, warnings=document.ocr_warnings,
                    failure={'code': document.failure_code, 'message': document.failure_message,
                             'retryable': document.failure_retryable} if document.failure_code else None,
                    can_retry=retry_eligible(document),
                    processing={'attempt_count': document.attempt_count,
                                'started_at': document.processing_started_at.isoformat() if document.processing_started_at else None,
                                'completed_at': document.processing_completed_at.isoformat() if document.processing_completed_at else None,
                                'next_attempt_at': document.next_attempt_at.isoformat() if document.next_attempt_at else None,
                                'lease_expires_at': document.lease_expires_at.isoformat() if document.lease_expires_at else None})
    return data
