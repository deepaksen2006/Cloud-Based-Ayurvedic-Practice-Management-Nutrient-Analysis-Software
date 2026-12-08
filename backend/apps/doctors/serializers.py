from decimal import Decimal
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework import serializers
from apps.authentication.sessions import SessionRefreshToken as RefreshToken

from .models import DoctorProfile
from .credentials import KEY, validate_credential
from apps.community_care.validators import validate_phone, validate_registration
from apps.community_care.serializers import StrictInput
from apps.authentication.serializers import RegistrationConflict

User = get_user_model()


class DoctorProfileSerializer(StrictInput, serializers.ModelSerializer):
    expected_revision = serializers.IntegerField(min_value=1, required=False, write_only=True)
    degree_certificate = serializers.FileField(required=False, write_only=True)
    credential_available = serializers.SerializerMethodField()
    verification_history = serializers.SerializerMethodField()
    affiliations = serializers.SerializerMethodField()
    review_access = serializers.SerializerMethodField()

    def get_credential_available(self, obj):
        return bool(obj.credential_sha256 and obj.degree_certificate and KEY.fullmatch(obj.degree_certificate.name))

    def get_review_access(self, obj):
        from apps.agentic_reports.review_integrity import verified_doctor
        return verified_doctor(obj)

    def get_affiliations(self, obj):
        return [{'id': item.pk, 'hospital_name': item.hospital.name,
                 'hospital_id': item.hospital_id, 'active': item.is_active,
                 'verified': item.is_active and item.hospital.is_active and item.hospital.verification_status == 'VERIFIED'}
                for item in obj.care_affiliations.select_related('hospital').all()]

    def get_verification_history(self, obj):
        from apps.community_care.models import VerificationAudit
        return list(VerificationAudit.objects.filter(record_type='DOCTOR', record_id=obj.pk)
                    .values('id', 'action', 'new_status', 'reason', 'timestamp', 'actor_id')[:30])

    def validate_degree_certificate(self, value):
        return validate_credential(value)

    def validate_bams_registration_number(self, value):
        value = value.strip().upper(); validate_registration(value)
        return value

    @transaction.atomic
    def update(self, instance, validated_data):
        from apps.community_care.services import checked_save, check_revision, lock_doctor_accounts
        lock_doctor_accounts(instance.pk, self.context['request'].user)
        current = DoctorProfile.objects.select_for_update().get(pk=instance.pk)
        expected = validated_data.pop('expected_revision', None)
        if expected is not None:
            check_revision(current, expected)
        credential = validated_data.get('degree_certificate')
        if credential:
            validated_data['credential_sha256'] = credential.credential_sha256
        for field, value in validated_data.items():
            setattr(current, field, value)
        return checked_save(current, self.context['request'].user)

    class Meta:
        model = DoctorProfile
        fields = ['id', 'full_name', 'phone', 'email', 'bams_registration_number', 'registration_council',
                  'registration_jurisdiction', 'qualifications', 'specialization', 'experience', 'clinic_name',
                  'consultation_fee', 'bio', 'profile_image', 'degree_certificate', 'credential_available',
                  'credential_sha256', 'is_verified', 'verification_status', 'is_active', 'revision',
                  'is_online', 'available_timings', 'created_at', 'expected_revision', 'verification_history',
                  'affiliations', 'review_access']
        read_only_fields = ['id', 'email', 'is_verified', 'verification_status', 'is_active', 'revision',
                            'created_at', 'credential_sha256', 'is_online']


class DoctorRegisterSerializer(StrictInput, serializers.Serializer):
    identity_exists=False
    full_name = serializers.CharField(max_length=160)
    phone = serializers.CharField(max_length=20)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8, max_length=128)
    bams_registration_number = serializers.CharField(max_length=80)
    registration_council = serializers.CharField(max_length=180)
    registration_jurisdiction = serializers.CharField(max_length=160)
    qualifications = serializers.ListField(child=serializers.CharField(max_length=200), min_length=1, max_length=50)
    specialization = serializers.CharField(max_length=140)
    experience = serializers.IntegerField(min_value=0, max_value=70)
    clinic_name = serializers.CharField(max_length=180)
    consultation_fee = serializers.DecimalField(max_digits=8, decimal_places=2, min_value=Decimal('0'))
    bio = serializers.CharField(required=False, allow_blank=True, max_length=4000)
    profile_image = serializers.ImageField(required=False, allow_null=True)
    degree_certificate = serializers.FileField(required=False)

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists() or User.objects.filter(username__iexact=value).exists() or DoctorProfile.objects.filter(email__iexact=value).exists():
            self.identity_exists=True
        return value

    def validate_phone(self, value):
        validate_phone(value)
        if DoctorProfile.objects.filter(phone=value).exists():
            self.identity_exists=True
        return value

    def validate_bams_registration_number(self, value):
        value = value.strip().upper(); validate_registration(value)
        if DoctorProfile.objects.filter(bams_registration_number__iexact=value).exists():
            self.identity_exists=True
        return value

    def validate_degree_certificate(self, value):
        return validate_credential(value)

    def validate(self, attrs):
        user = User(username=attrs.get('email'), email=attrs.get('email'), first_name=attrs.get('full_name'))
        try:
            validate_password(attrs['password'], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'password': exc.messages}) from exc
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        from apps.community_care.services import checked_save
        password = validated_data.pop('password')
        credential = validated_data.get('degree_certificate')
        if credential:
            validated_data['credential_sha256'] = credential.credential_sha256
        try:
            with transaction.atomic():
                user = User.objects.create_user(username=validated_data['email'], email=validated_data['email'],
                    password=password, first_name=validated_data['full_name'])
                return checked_save(DoctorProfile(user=user, created_by=user, **validated_data), user)
        except IntegrityError as exc:
            raise RegistrationConflict() from exc


class DoctorLoginSerializer(StrictInput, serializers.Serializer):
    identifier = serializers.CharField(max_length=254)
    password = serializers.CharField(write_only=True, max_length=128)

    def validate(self, attrs):
        identifier = attrs['identifier'].strip()
        profile = DoctorProfile.objects.filter(email__iexact=identifier).select_related('user').first()
        if profile is None:
            profile = DoctorProfile.objects.filter(phone=identifier).select_related('user').first()
        candidate = profile.user if profile else None
        user = authenticate(username=candidate.username if candidate else identifier, password=attrs['password'])
        if user is None or candidate is None or user.pk != candidate.pk:
            raise serializers.ValidationError('Invalid doctor credentials.')
        attrs['user'] = user
        return attrs

    def to_representation(self, instance):
        user = instance['user']; refresh = RefreshToken.for_user(user,purpose="doctor")
        return {'refresh': str(refresh), 'access': str(refresh.access_token),
                'is_verified': user.doctor_profile.is_verified,
                'verification_status': user.doctor_profile.verification_status}


class DoctorStatusSerializer(StrictInput, serializers.Serializer):
    is_online = serializers.BooleanField()
    available_timings = serializers.CharField(required=False, allow_blank=True, max_length=160)
    expected_revision = serializers.IntegerField(min_value=1, required=False)
