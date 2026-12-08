from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import TokenError
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.contrib.auth.hashers import make_password
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from .rate_limits import AuthenticationThrottle
from .serializers import RegistrationConflict
from . import sessions
from .models import AuthSession

from apps.authentication.serializers import PatientLoginSerializer, PatientRegisterSerializer


REGISTRATION_MESSAGE='If these details can be registered, you can continue to sign in. Otherwise, use your existing account or contact support.'


@method_decorator(sensitive_post_parameters('__ALL__'),name='dispatch')
class PrivateAuthView(APIView):
    throttle_classes=[AuthenticationThrottle]
    auth_rate_scope='session_management'
    def finalize_response(self,request,response,*args,**kwargs):
        response=super().finalize_response(request,response,*args,**kwargs)
        response['Cache-Control']='private, no-store';response['X-Content-Type-Options']='nosniff'
        return response


class PatientRegisterView(PrivateAuthView):
    auth_rate_scope='registration'
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = PatientRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.identity_exists:
            make_password(serializer.validated_data['password'])
        else:
            try:serializer.save()
            except RegistrationConflict:pass
        return Response({'message':REGISTRATION_MESSAGE},status=202)


class PatientLoginView(PrivateAuthView):
    auth_rate_scope='login'
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = PatientLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.to_representation(serializer.validated_data))


class RefreshInput(serializers.Serializer):
    refresh=serializers.CharField(max_length=8192,trim_whitespace=False)


class SessionRefreshView(PrivateAuthView):
    auth_rate_scope='refresh'
    authentication_classes=[]
    permission_classes=[permissions.AllowAny]
    def get_authenticate_header(self,request):
        return 'Bearer realm="api"'
    def post(self,request):
        payload=RefreshInput(data=request.data);payload.is_valid(raise_exception=True)
        try:access=sessions.refresh_access(payload.validated_data['refresh'])
        except TokenError as exc:raise sessions.invalid() from exc
        return Response({'access':access})


class SessionLogoutView(SessionRefreshView):
    auth_rate_scope='logout'
    def post(self,request):
        payload=RefreshInput(data=request.data);payload.is_valid(raise_exception=True)
        try:sessions.logout_refresh(payload.validated_data['refresh'])
        except TokenError as exc:raise sessions.invalid() from exc
        return Response(status=204)


class SessionLogoutAllView(PrivateAuthView):
    permission_classes=[permissions.IsAuthenticated]
    def post(self,request):
        sessions.revoke_all(request.user.pk)
        return Response(status=204)


class SessionListView(PrivateAuthView):
    permission_classes=[permissions.IsAuthenticated]
    def get(self,request):
        rows=AuthSession.objects.filter(user=request.user).order_by('-created_at').values(
            'id','purpose','created_at','expires_at','revoked_at','revoke_reason')[:100]
        return Response(list(rows))


class SessionRevokeView(PrivateAuthView):
    permission_classes=[permissions.IsAuthenticated]
    @transaction.atomic
    def post(self,request,pk):
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        row=get_object_or_404(AuthSession.objects.select_for_update(),pk=pk,user=request.user)
        sessions.revoke_locked(row,'DEVICE_REVOKED')
        return Response(status=204)


class PasswordChangeInput(serializers.Serializer):
    current_password=serializers.CharField(max_length=128,trim_whitespace=False)
    new_password=serializers.CharField(max_length=128,trim_whitespace=False)


class PasswordChangeView(PrivateAuthView):
    auth_rate_scope='password_change'
    permission_classes=[permissions.IsAuthenticated]
    @transaction.atomic
    def post(self,request):
        payload=PasswordChangeInput(data=request.data);payload.is_valid(raise_exception=True)
        user=get_user_model().objects.select_for_update().get(pk=request.user.pk)
        if not user.check_password(payload.validated_data['current_password']):
            raise serializers.ValidationError({'current_password':'Current password is incorrect.'})
        try:validate_password(payload.validated_data['new_password'],user=user)
        except DjangoValidationError as exc:raise serializers.ValidationError({'new_password':exc.messages}) from exc
        user.set_password(payload.validated_data['new_password']);user.save(update_fields=['password'])
        return Response(status=204)
