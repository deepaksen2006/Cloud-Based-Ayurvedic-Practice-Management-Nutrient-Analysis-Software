from __future__ import annotations

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from apps.authentication.sessions import SessionRefreshToken as RefreshToken
from django.db import IntegrityError,transaction


class RegistrationConflict(Exception):
    """An internal duplicate race; the public registration outcome stays generic."""


User = get_user_model()


class PatientRegisterSerializer(serializers.Serializer):
    identity_exists=False
    identifier = serializers.EmailField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8,max_length=128,trim_whitespace=False)

    def validate_identifier(self, value):
        identifier = value.strip().lower()
        if not identifier:
            raise serializers.ValidationError("Email is required.")
        if User.objects.filter(username__iexact=identifier).exists() or User.objects.filter(email__iexact=identifier).exists():
            self.identity_exists=True
        return identifier

    def validate(self, attrs):
        validate_password(attrs["password"])
        return attrs

    def create(self, validated_data):
        identifier = validated_data["identifier"]
        try:
            with transaction.atomic():
                return User.objects.create_user(username=identifier,email=identifier,password=validated_data['password'])
        except IntegrityError as exc:raise RegistrationConflict() from exc

    def to_representation(self, user):
        refresh = RefreshToken.for_user(user)
        return {
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
            },
        }


class PatientLoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=254)
    password = serializers.CharField(write_only=True,max_length=128,trim_whitespace=False)

    def validate(self, attrs):
        identifier = attrs["identifier"].strip()
        if '@' in identifier:
            identifier = identifier.lower()  # Registration stores normalized email identifiers.
        password = attrs["password"]
        user = User.objects.filter(username=identifier).first()
        if user is None and "@" in identifier:
            user = User.objects.filter(email=identifier).first()
        # ModelBackend burns a password hash for missing identities, too.
        authenticated = authenticate(username=user.username if user else identifier, password=password)
        if authenticated is None:
            raise serializers.ValidationError("Invalid credentials.")
        attrs["user"] = authenticated
        return attrs

    def to_representation(self, instance):
        user = instance["user"]
        refresh = RefreshToken.for_user(user)
        return {
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
            },
        }
