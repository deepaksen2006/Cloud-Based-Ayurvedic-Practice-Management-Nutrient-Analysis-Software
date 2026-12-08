from rest_framework import generics, permissions, status
from rest_framework.parsers import FormParser, MultiPartParser, JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import NotFound, PermissionDenied
from django.contrib.auth.hashers import make_password
from apps.authentication.views import REGISTRATION_MESSAGE
from apps.authentication.serializers import RegistrationConflict
from apps.authentication.rate_limits import AuthenticationThrottle

from .models import DoctorProfile
from .permissions import IsDoctor
from .serializers import (
    DoctorLoginSerializer,
    DoctorProfileSerializer,
    DoctorRegisterSerializer,
    DoctorStatusSerializer,
)


class PrivateResponseMixin:
    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'private, no-store, max-age=0'
        response['X-Content-Type-Options'] = 'nosniff'
        return response


class DoctorRegisterView(PrivateResponseMixin, generics.CreateAPIView):
    throttle_classes=[AuthenticationThrottle]
    auth_rate_scope='registration'
    authentication_classes = []
    serializer_class = DoctorRegisterSerializer
    permission_classes = [permissions.AllowAny]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.identity_exists:make_password(serializer.validated_data['password'])
        else:
            try:serializer.save()
            except RegistrationConflict:pass
        return Response({'message':REGISTRATION_MESSAGE},status=202)


class DoctorLoginView(PrivateResponseMixin, APIView):
    auth_doctor_login=True
    throttle_classes=[AuthenticationThrottle]
    auth_rate_scope='login'
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = DoctorLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.to_representation(serializer.validated_data))


class VerifiedDoctorListView(generics.ListAPIView):
    # Retain legacy URLs, but never expose private contact/certificate fields.
    from apps.community_care.serializers import PublicDoctorSerializer
    from apps.community_care.views import CarePagination
    serializer_class = PublicDoctorSerializer
    pagination_class = CarePagination
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        from apps.community_care.views import public_doctors
        return public_doctors().order_by("full_name", "id")


class DoctorProfileView(PrivateResponseMixin, generics.RetrieveAPIView):
    serializer_class = DoctorProfileSerializer
    permission_classes = [IsDoctor]

    def get_object(self):
        return self.request.user.doctor_profile


class DoctorProfileUpdateView(PrivateResponseMixin, generics.UpdateAPIView):
    throttle_classes=[AuthenticationThrottle]
    auth_rate_scope='doctor_credentials'
    serializer_class = DoctorProfileSerializer
    permission_classes = [IsDoctor]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_object(self):
        return self.request.user.doctor_profile


class DoctorStatusView(PrivateResponseMixin, APIView):
    permission_classes = [IsDoctor]

    @transaction.atomic
    def put(self, request):
        serializer = DoctorStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        from apps.community_care.services import check_revision, lock_doctor_accounts
        from apps.agentic_reports.review_integrity import verified_doctor
        lock_doctor_accounts(request.user.doctor_profile.pk, request.user)
        profile = DoctorProfile.objects.select_for_update().get(user=request.user)
        if serializer.validated_data.get('expected_revision') is not None:
            check_revision(profile, serializer.validated_data['expected_revision'])
        if serializer.validated_data['is_online'] and not verified_doctor(profile):
            raise PermissionDenied('Verified active doctor access is required to go online.')
        profile.is_online = serializer.validated_data["is_online"]
        profile.available_timings = serializer.validated_data.get("available_timings", profile.available_timings)
        profile._care_actor = request.user
        profile.save(update_fields=["is_online", "available_timings"])
        return Response(DoctorProfileSerializer(profile, context={"request": request}).data)


class DoctorSubmitCredentialsView(PrivateResponseMixin, APIView):
    throttle_classes=[AuthenticationThrottle]
    auth_rate_scope='doctor_submission'
    permission_classes = [IsDoctor]

    @transaction.atomic
    def post(self, request):
        from apps.community_care.serializers import TransitionSerializer
        from apps.community_care.services import check_revision, submission_errors, checked_save, Conflict, lock_doctor_accounts
        payload = TransitionSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        lock_doctor_accounts(request.user.doctor_profile.pk, request.user)
        doctor = DoctorProfile.objects.select_for_update().get(user=request.user)
        check_revision(doctor, payload.validated_data['expected_revision'])
        if doctor.verification_status not in {'DRAFT', 'REJECTED'}:
            raise Conflict('Only draft or rejected credentials may be submitted; suspension requires an authorized verifier.')
        if not doctor.is_active:
            raise PermissionDenied('This doctor account is inactive. Contact the verification team.')
        submission_errors(doctor)
        doctor.verification_status = 'PENDING'
        checked_save(doctor, request.user, action='SUBMIT', reason=payload.validated_data['reason'])
        return Response(DoctorProfileSerializer(doctor, context={'request':request}).data)


class DoctorCredentialView(PrivateResponseMixin, APIView):
    from rest_framework.authentication import SessionAuthentication
    from apps.authentication.authentication import SessionJWTAuthentication as JWTAuthentication
    authentication_classes = [JWTAuthentication, SessionAuthentication]
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        import hashlib
        from pathlib import Path
        from django.http import HttpResponse
        from .credentials import KEY, MAX_CREDENTIAL_BYTES, ensure_storage_ready
        from apps.community_care.permissions import can_verify
        doctor = get_object_or_404(DoctorProfile, pk=pk)
        if doctor.user_id != request.user.pk and not can_verify(request.user):
            raise NotFound('Credential not found.')
        if not doctor.degree_certificate or not KEY.fullmatch(doctor.degree_certificate.name):
            raise NotFound('Private credential unavailable. Legacy documents require reviewed migration or resubmission.')
        ensure_storage_ready()
        try:
            with doctor.degree_certificate.open('rb') as handle:
                data = handle.read(MAX_CREDENTIAL_BYTES + 1)
        except FileNotFoundError as exc:
            raise NotFound('Private credential unavailable.') from exc
        if len(data) > MAX_CREDENTIAL_BYTES or hashlib.sha256(data).hexdigest() != doctor.credential_sha256:
            from apps.community_care.services import Conflict
            raise Conflict('Credential integrity check failed.')
        extension = Path(doctor.degree_certificate.name).suffix.lstrip('.')
        response = HttpResponse(data, content_type={'pdf':'application/pdf','png':'image/png','jpg':'image/jpeg'}[extension])
        response['Content-Disposition'] = f'attachment; filename="doctor-credential-{doctor.pk}.{extension}"'
        return response
