from uuid import uuid4
from django.conf import settings
from django.db import models
from django.core.exceptions import ValidationError


class AuthRateBucket(models.Model):
    """Shared, bounded-window counters. Identities are keyed HMACs, never raw PII."""
    key = models.CharField(max_length=64, primary_key=True, editable=False)
    hits = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)


class AuthSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='auth_sessions')
    purpose = models.CharField(max_length=12, default='patient')
    refresh_digest = models.CharField(max_length=64, editable=False)
    password_stamp = models.CharField(max_length=64, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoke_reason = models.CharField(max_length=32, blank=True)

    class Meta:
        indexes = [models.Index(fields=['user','revoked_at'], name='auth_user_active_session_idx')]


class SessionAudit(models.Model):
    session = models.ForeignKey(AuthSession, on_delete=models.PROTECT, related_name='events')
    action = models.CharField(max_length=32)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at','pk']

    def save(self,*args,**kwargs):
        if self.pk:raise ValidationError('Session audit is append only.')
        return super().save(*args,**kwargs)

    def delete(self,*args,**kwargs):
        raise ValidationError('Session audit is append only.')
