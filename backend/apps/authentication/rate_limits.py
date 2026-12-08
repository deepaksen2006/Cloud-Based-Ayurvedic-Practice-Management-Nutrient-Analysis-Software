"""Atomic multi-worker authentication budgets using the existing PostgreSQL DB.

IP budgets are consumed before allocating account buckets. No process-local
cache or fuzzy read/modify/write cache throttle is a security boundary.
"""
import hashlib
import hmac
import ipaddress
import logging
import math
from datetime import datetime, timezone

from django.conf import settings
from django.db import connection, transaction, DatabaseError
from rest_framework.exceptions import APIException, Throttled
from rest_framework.throttling import BaseThrottle
from rest_framework_simplejwt.exceptions import TokenError, InvalidToken
from .models import AuthRateBucket

logger = logging.getLogger('vedamrit.auth_security')

# (requests, seconds), every attempt, including successful authentication.
POLICIES = {
    'login': {'ip': [(30,60),(300,3600)], 'account': [(5,900)]},
    'registration': {'ip': [(10,3600)], 'account': [(3,3600)]},
    'refresh': {'ip': [(180,60)], 'account': [(120,60)], 'session': [(60,60)]},
    'logout': {'ip': [(180,60)], 'account': [(120,60)], 'session': [(60,60)]},
    'session_management': {'ip': [(90,60)], 'account': [(30,60)]},
    'password_change': {'ip': [(20,3600)], 'account': [(5,3600)]},
    'doctor_credentials': {'ip': [(60,3600)], 'account': [(20,3600)]},
    'doctor_submission': {'ip': [(20,3600)], 'account': [(5,3600)]},
    'admin_login': {'ip': [(20,300)], 'account': [(5,900)]},
}


class RateLimitUnavailable(APIException):
    status_code = 503
    default_detail = 'Authentication protection is temporarily unavailable. Please retry later.'
    default_code = 'authentication_unavailable'


def canonical_ip(value):
    try:
        address = ipaddress.ip_address(value)
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        return str(address)
    except (ValueError, TypeError):
        return 'unknown'


def identity(value):
    return value.strip().casefold()[:254] if isinstance(value, str) else ''


def login_account(value,doctor=False):
    """Bind supported login aliases to one target budget; never expose the lookup."""
    if not value:return ''
    try:
        if doctor:
            from apps.doctors.models import DoctorProfile
            row=DoctorProfile.objects.filter(email__iexact=value).values_list('user_id',flat=True).first()
            if row is None:row=DoctorProfile.objects.filter(phone=value).values_list('user_id',flat=True).first()
        else:
            from django.contrib.auth import get_user_model
            users=get_user_model().objects
            row=users.filter(username=value).values_list('pk',flat=True).first()
            if row is None and '@' in value:row=users.filter(email=value).values_list('pk',flat=True).first()
        return f'user:{row}' if row is not None else 'input:'+value
    except DatabaseError as exc:raise RateLimitUnavailable() from exc


def bucket_key(scope, dimension, value, window, period):
    message = f'{scope}\0{dimension}\0{value}\0{window}\0{period}'.encode()
    return hmac.new(settings.AUTH_RATE_LIMIT_KEY.encode(), message, hashlib.sha256).hexdigest()


def database_time():
    with connection.cursor() as cursor:
        cursor.execute('SELECT EXTRACT(EPOCH FROM statement_timestamp())')
        return float(cursor.fetchone()[0])


@transaction.atomic
def consume(scope, dimension, value, rules):
    if connection.vendor != 'postgresql':
        raise RateLimitUnavailable()
    # One authoritative clock for all workers; never trust a client's timestamp.
    now = database_time()
    buckets = []
    for limit, period in rules:
        window = math.floor(now / period)
        key = bucket_key(scope, dimension, value, window, period)
        expires = datetime.fromtimestamp((window+1)*period, tz=timezone.utc)
        buckets.append((key, int(limit), expires))
    rows = []
    table = connection.ops.quote_name(AuthRateBucket._meta.db_table)
    # Consistent ordering also handles concurrent first-use inserts safely.
    for key, limit, expires in sorted(buckets):
        with connection.cursor() as cursor:
            cursor.execute(f'INSERT INTO {table} (key,hits,expires_at) VALUES (%s,0,%s) ON CONFLICT (key) DO NOTHING', [key,expires])
        row = AuthRateBucket.objects.select_for_update().get(pk=key)
        rows.append((row,limit,expires))
    wait = max((max(1,math.ceil(expires.timestamp()-now)) for row,limit,expires in rows if row.hits>=limit), default=0)
    if not wait:
        for row,_,_ in rows:
            row.hits += 1
            row.save(update_fields=['hits'])
    return wait


def enforce(scope, ip, account='', session='', *, ip_only=False, skip_ip=False):
    if not settings.AUTH_RATE_LIMITS_ENABLED:
        return
    policy = getattr(settings, 'AUTH_RATE_LIMIT_POLICIES', POLICIES).get(scope)
    if not policy:
        raise RateLimitUnavailable()
    try:
        wait = 0 if skip_ip else consume(scope,'ip',canonical_ip(ip),policy['ip'])
        if not wait and not ip_only:
            for dimension,value in [('account',account),('session',session)]:
                if value and dimension in policy:
                    wait = consume(scope,dimension,value,policy[dimension])
                    if wait: break
    except DatabaseError as exc:
        # Do not log SQL, identifiers, tokens, input, or exception text.
        logger.error('authentication_rate_storage_unavailable')
        raise RateLimitUnavailable() from exc
    if wait:
        logger.warning('authentication_throttled scope=%s',scope)
        raise Throttled(wait=wait,detail='Too many requests. Please wait before retrying.')


class AuthenticationThrottle(BaseThrottle):
    def allow_request(self, request, view):
        scope = view.auth_rate_scope
        ip=getattr(request._request,'auth_client_ip',request.META.get('REMOTE_ADDR',''))
        enforce(scope,ip,ip_only=True)
        account = str(request.user.pk) if request.user and request.user.is_authenticated else ''
        session = ''
        if scope in ('login','registration'):
            data = request.data
            if isinstance(data,dict):
                account = identity(data.get('identifier') or data.get('email'))
                if scope=='login':account=login_account(account,getattr(view,'auth_doctor_login',False))
        elif scope in ('refresh','logout'):
            data = request.data
            raw = data.get('refresh') if isinstance(data,dict) else None
            if isinstance(raw,str) and len(raw)<=8192:
                from .sessions import SessionRefreshToken,claims
                try:
                    uid,sid = claims(SessionRefreshToken(raw))
                    account,session = str(uid),str(sid)
                except (TokenError,InvalidToken,ValueError,TypeError):
                    pass
        enforce(scope,ip,account,session,skip_ip=True)
        return True
