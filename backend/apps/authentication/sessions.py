"""SimpleJWT signatures plus a server-owned, revocable session boundary.

No raw token is retained. User-row then session-row locking serializes login,
password changes, refresh and revocation across processes/devices.
"""
from datetime import datetime, timezone as dt_timezone
from hashlib import sha256
from uuid import UUID
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework_simplejwt.tokens import RefreshToken, AccessToken
from rest_framework_simplejwt.exceptions import InvalidToken
from .models import AuthSession, SessionAudit


def stamp(user):
    return salted_hmac('vedamrit.auth.password.v1',user.password,algorithm='sha256').hexdigest()


def invalid():
    return InvalidToken('Session expired, revoked, or invalid. Sign in again.')


def claims(token):
    try:
        uid=token['user_id'];sid=token['sid']
        if isinstance(uid,bool) or not str(uid).isdigit() or int(uid)<1 or type(token['sv']) is not int or token['sv']!=1:
            raise ValueError()
        return int(uid),UUID(str(sid))
    except (KeyError,ValueError,TypeError,AttributeError) as exc:
        raise invalid() from exc


def validate_session(token,user,session,*,refresh=False):
    if (not user.is_active or session is None or session.user_id!=user.pk or session.revoked_at is not None
        or session.expires_at<=timezone.now() or not constant_time_compare(session.password_stamp,stamp(user))):
        raise invalid()
    if refresh and not constant_time_compare(session.refresh_digest,sha256(str(token.get('jti','')).encode()).hexdigest()):
        raise invalid()
    return session


class SessionRefreshToken(RefreshToken):
    @classmethod
    @transaction.atomic
    def for_user(cls,user,purpose='patient'):
        current=get_user_model().objects.select_for_update().get(pk=user.pk)
        if not current.is_active or current.password!=user.password:raise invalid()
        token=super().for_user(current)
        session=AuthSession.objects.create(user=current,purpose=purpose,refresh_digest=sha256(token['jti'].encode()).hexdigest(),
            password_stamp=stamp(current),expires_at=datetime.fromtimestamp(token['exp'],tz=dt_timezone.utc))
        token['sid']=str(session.pk);token['sv']=1
        SessionAudit.objects.create(session=session,action='ISSUED')
        return token


class SessionAccessToken(AccessToken):
    """Session-aware fixture/service issuance; verification still uses SimpleJWT."""
    @classmethod
    def for_user(cls,user):
        return SessionRefreshToken.for_user(user).access_token


def revoke_locked(session,reason):
    if session.revoked_at is None:
        session.revoked_at=timezone.now();session.revoke_reason=reason
        session.save(update_fields=['revoked_at','revoke_reason'])
        SessionAudit.objects.create(session=session,action=reason)


@transaction.atomic
def revoke_all(user_id,reason='LOGOUT_ALL'):
    get_user_model().objects.select_for_update().get(pk=user_id)
    for session in AuthSession.objects.select_for_update().filter(user_id=user_id,revoked_at__isnull=True).order_by('pk'):
        revoke_locked(session,reason)


@transaction.atomic
def refresh_access(raw):
    token=SessionRefreshToken(raw);uid,sid=claims(token)
    user=get_user_model().objects.select_for_update().filter(pk=uid).first()
    if user is None:raise invalid()
    session=AuthSession.objects.select_for_update().filter(pk=sid).first()
    validate_session(token,user,session,refresh=True)
    # Fixed refresh lifetime; no sliding renewal, rotation race or raw-token table.
    access=token.access_token
    SessionAudit.objects.create(session=session,action='REFRESHED')
    return str(access)


@transaction.atomic
def logout_refresh(raw):
    token=SessionRefreshToken(raw);uid,sid=claims(token)
    user=get_user_model().objects.select_for_update().filter(pk=uid).first()
    if user is None:raise invalid()
    session=AuthSession.objects.select_for_update().filter(pk=sid,user_id=uid).first()
    if session is None or not constant_time_compare(session.refresh_digest,sha256(token['jti'].encode()).hexdigest()):raise invalid()
    revoke_locked(session,'LOGOUT')
