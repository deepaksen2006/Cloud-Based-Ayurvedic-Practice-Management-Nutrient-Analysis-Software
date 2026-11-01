from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from .storage import private_storage


class DocumentStatus(models.TextChoices):
    QUEUED = 'queued', 'Queued'
    PROCESSING = 'processing', 'Processing'
    COMPLETED = 'completed', 'Completed'
    COMPLETED_WITH_WARNINGS = 'completed_with_warnings', 'Completed with warnings'
    NO_READABLE_TEXT = 'no_readable_text', 'No readable text'
    FAILED = 'failed', 'Failed'
    DELETION_REQUESTED = 'deletion_requested', 'Deletion requested'


class MedicalDocument(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='medical_documents')
    original = models.FileField(storage=private_storage, max_length=200, editable=False)
    original_name = models.CharField(max_length=180)
    mime_type = models.CharField(max_length=32)
    size_bytes = models.PositiveIntegerField()
    content_sha256 = models.CharField(max_length=64, editable=False)
    page_count = models.PositiveIntegerField()
    title = models.CharField(max_length=180)
    document_type = models.CharField(max_length=40, default='auto')
    patient_reported_date = models.DateField(null=True, blank=True)
    provider = models.CharField(max_length=180, blank=True)
    notes = models.CharField(max_length=2000, blank=True)
    status = models.CharField(max_length=24, choices=DocumentStatus.choices, default=DocumentStatus.QUEUED)
    revision = models.PositiveIntegerField(default=1)
    attempt_count = models.PositiveIntegerField(default=0)
    attempt_token = models.UUIDField(null=True, blank=True, editable=False)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    lease_expires_at = models.DateTimeField(null=True, blank=True)
    processing_started_at = models.DateTimeField(null=True, blank=True)
    processing_completed_at = models.DateTimeField(null=True, blank=True)
    failure_code = models.CharField(max_length=64, blank=True)
    failure_message = models.CharField(max_length=240, blank=True)
    failure_retryable = models.BooleanField(default=False)
    extraction_version = models.PositiveIntegerField(default=0)
    extracted_json = models.JSONField(default=dict, blank=True)
    ocr_warnings = models.JSONField(default=list, blank=True)
    review_required = models.BooleanField(default=True)
    verified = models.BooleanField(default=False)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deletion_requested_at = models.DateTimeField(null=True, blank=True)
    purged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-uploaded_at', '-id']
        indexes = [models.Index(fields=['owner', '-uploaded_at', '-id'], name='meddoc_owner_history'),
                   models.Index(fields=['status', 'next_attempt_at'], name='meddoc_queue_due'),
                   models.Index(fields=['lease_expires_at'], name='meddoc_lease_expiry')]
        constraints = [
            models.CheckConstraint(condition=Q(status__in=DocumentStatus.values), name='meddoc_valid_status'),
            models.CheckConstraint(condition=Q(size_bytes__gte=1, size_bytes__lte=10485760), name='meddoc_size_limit'),
            models.CheckConstraint(condition=Q(page_count__gte=1, page_count__lte=20), name='meddoc_page_limit'),
            models.CheckConstraint(condition=Q(revision__gte=1), name='meddoc_positive_revision'),
            models.CheckConstraint(condition=Q(verified=False), name='meddoc_unverified_only'),
            models.CheckConstraint(condition=Q(mime_type__in=['application/pdf', 'image/jpeg', 'image/png']), name='meddoc_valid_mime'),
            models.CheckConstraint(condition=(Q(status='deletion_requested', deletion_requested_at__isnull=False) |
                (~Q(status='deletion_requested') & Q(deletion_requested_at__isnull=True, purged_at__isnull=True))), name='meddoc_deletion_state'),
            models.CheckConstraint(condition=(Q(purged_at__isnull=True) & ~Q(original='')) |
                Q(purged_at__isnull=False, status='deletion_requested', original=''), name='meddoc_original_lifecycle'),
            models.UniqueConstraint(fields=['original'], condition=~Q(original=''), name='meddoc_unique_original'),
            models.CheckConstraint(condition=(Q(status='processing', attempt_token__isnull=False, lease_expires_at__isnull=False) |
                (~Q(status='processing') & Q(attempt_token__isnull=True, lease_expires_at__isnull=True))), name='meddoc_processing_lease'),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            previous = type(self).objects.only('owner_id').get(pk=self.pk)
            if previous.owner_id != self.owner_id:
                raise ValidationError('Document ownership is immutable.')
        return super().save(*args, **kwargs)

    def __str__(self):
        return str(self.pk)  # no filename, patient name or extracted text


class DocumentProcessingAttempt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    document = models.ForeignKey(MedicalDocument, on_delete=models.CASCADE, related_name='processing_attempts')
    number = models.PositiveIntegerField()
    status = models.CharField(max_length=16, default='queued', choices=[(s, s) for s in ('queued', 'processing', 'completed', 'failed', 'cancelled')])
    queued_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    lease_expires_at = models.DateTimeField(null=True, blank=True)
    error_code = models.CharField(max_length=64, blank=True)
    request_id = models.UUIDField(default=uuid4)
    contract_version = models.CharField(max_length=40, blank=True)
    engine_profile = models.CharField(max_length=40, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['document', 'number'], name='medattempt_unique_number'),
                       models.CheckConstraint(condition=Q(number__gte=1), name='medattempt_positive_number'),
                       models.CheckConstraint(condition=Q(status__in=['queued', 'processing', 'completed', 'failed', 'cancelled']), name='medattempt_valid_status'),
                       models.UniqueConstraint(fields=['document'], condition=Q(status='processing'), name='medattempt_one_active')]


class DocumentReview(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    document = models.ForeignKey(MedicalDocument, on_delete=models.CASCADE, related_name='reviews')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='medical_document_reviews')
    extraction_version = models.PositiveIntegerField()
    document_revision = models.PositiveIntegerField()
    acknowledged = models.BooleanField(default=False)
    corrections = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(extraction_version__gte=1, document_revision__gte=1), name='medreview_positive_versions')]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError('Reviews are append-only.')
        if self.actor_id != self.document.owner_id:
            raise ValidationError('Patient review must belong to the document owner.')
        return super().save(*args, **kwargs)


class UploadIdempotencyBinding(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='medical_upload_bindings')
    key = models.UUIDField()
    document = models.OneToOneField(MedicalDocument, on_delete=models.PROTECT, related_name='upload_binding')
    fingerprint = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['owner', 'key'], name='medupload_owner_key_unique')]

    def save(self, *args, **kwargs):
        if self.owner_id != self.document.owner_id:
            raise ValidationError('Upload binding owner must match the document owner.')
        return super().save(*args, **kwargs)


class DocumentRetryBinding(models.Model):
    """Durable owner/action idempotency; never creates a second document."""
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='medical_retry_bindings')
    document = models.ForeignKey(MedicalDocument, on_delete=models.CASCADE, related_name='retry_bindings')
    key = models.UUIDField()
    expected_revision = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['owner', 'key'], name='medretry_owner_key_unique'),
                       models.CheckConstraint(condition=Q(expected_revision__gte=1), name='medretry_positive_revision')]

    def save(self, *args, **kwargs):
        if self.owner_id != self.document.owner_id:
            raise ValidationError('Retry owner must match the document owner.')
        return super().save(*args, **kwargs)
