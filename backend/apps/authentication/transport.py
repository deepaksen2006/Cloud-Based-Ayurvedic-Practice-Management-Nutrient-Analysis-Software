"""Proxy trust is a deployment boundary, never a client-supplied assertion."""
import ipaddress
import re
from django.conf import settings
from django.http import JsonResponse
from .rate_limits import canonical_ip,enforce
from rest_framework.exceptions import Throttled,APIException

SENSITIVE_QUERY_KEYS = {'password','current_password','new_password','token','access','access_token','refresh','refresh_token','credential','api_key','secret','authorization'}


def private_error(status, message, retry=None):
    response=JsonResponse({'detail':message},status=status)
    response['Cache-Control']='private, no-store'
    if retry:response['Retry-After']=str(retry)
    return response


class TrustedTransportMiddleware:
    def __init__(self,get_response):
        self.get_response=get_response
        self.networks=[ipaddress.ip_network(value) for value in settings.AUTH_TRUSTED_PROXY_CIDRS]

    def __call__(self,request):
        peer=canonical_ip(request.META.get('REMOTE_ADDR',''))
        request.auth_client_ip=peer
        trusted=peer!='unknown' and any(ipaddress.ip_address(peer) in net for net in self.networks)
        forwarded=request.META.get('HTTP_X_FORWARDED_FOR','')
        proto=request.META.get('HTTP_X_FORWARDED_PROTO','')
        # Neither Django nor another application component should see unvalidated headers.
        for name in ('HTTP_FORWARDED','HTTP_X_FORWARDED_FOR','HTTP_X_FORWARDED_PROTO','HTTP_X_FORWARDED_HOST',
                     'HTTP_X_FORWARDED_PORT','HTTP_X_REAL_IP','HTTP_X_VEDAMRIT_FORWARDED_PROTO'):
            request.META.pop(name,None)
        request.get_host()  # Validate ALLOWED_HOSTS even when a view builds no absolute URL.
        if trusted and (forwarded or proto):
            # The edge must OVERWRITE these with one IP and one scheme, never append.
            client=canonical_ip(forwarded.strip())
            if client=='unknown' or proto not in ('http','https'):
                return private_error(400,'Invalid forwarding metadata.')
            request.auth_client_ip=client
            request.META['wsgi.url_scheme']=proto
            if hasattr(request,'scope'):request.scope['scheme']=proto
        if request.path.startswith(('/api/','/doctor/','/admin/')):
            if any(key.casefold() in SENSITIVE_QUERY_KEYS for key in request.GET):
                return private_error(400,'Credentials must not be supplied in URL parameters.')
            # No body or credentials are replayed through a redirect. The edge
            # should reject HTTP authentication POSTs before receiving a body.
            if settings.AUTH_REQUIRE_HTTPS and not request.is_secure() and request.method not in ('GET','HEAD','OPTIONS'):
                return private_error(400,'HTTPS is required.')
        return self.get_response(request)


class AdminAuthenticationThrottleMiddleware:
    def __init__(self,get_response):self.get_response=get_response
    def __call__(self,request):
        if request.method=='POST':
            scope=None;account=''
            if request.path=='/admin/login/':
                scope='admin_login';account=str(request.POST.get('username','')).strip().casefold()[:254]
            elif request.path=='/admin/password_change/' or re.fullmatch(r'/admin/auth/user/[^/]+/password/',request.path):
                scope='password_change'
                account=str(request.user.pk) if request.user.is_authenticated else ''
            if scope:
                try:enforce(scope,getattr(request,'auth_client_ip','unknown'),account)
                except Throttled as exc:return private_error(429,'Too many requests. Please wait before retrying.',max(1,int(exc.wait)))
                except APIException:return private_error(503,'Authentication protection is temporarily unavailable.')
        return self.get_response(request)
