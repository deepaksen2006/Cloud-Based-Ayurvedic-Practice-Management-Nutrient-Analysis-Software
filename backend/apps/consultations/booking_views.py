from datetime import timedelta
from django.conf import settings
from django.db.models import Exists, OuterRef
from django.utils import timezone
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.community_care.views import CarePagination, public_doctors, public_hospitals
from apps.community_care.models import DoctorHospitalAffiliation
from .models import ConsultationSlot, Appointment, ACTIVE_APPOINTMENT_STATUSES
from . import booking_services as services
from .booking_permissions import managed_slots, managed_appointments
from .booking_serializers import (PublicSlotSerializer, ManagedSlotSerializer, SlotCreateSerializer, SlotActiveSerializer,
    AvailabilityQuerySerializer, AppointmentCreateSerializer, AppointmentSerializer, ManagedAppointmentSerializer,
    CancelSerializer, AppointmentTransitionSerializer, AppointmentAuditSerializer, HospitalBookingSerializer)


class BookingEnabled(permissions.BasePermission):
    def has_permission(self, request, view):
        services.require_enabled()
        return True


class AvailabilityViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [permissions.AllowAny]
    serializer_class = PublicSlotSerializer
    pagination_class = CarePagination
    http_method_names = ["get", "head", "options"]

    def get_queryset(self):
        if not settings.BOOKING_API_ENABLED:
            return ConsultationSlot.objects.none()
        payload = AvailabilityQuerySerializer(data=self.request.query_params.dict())
        payload.is_valid(raise_exception=True)
        params = payload.validated_data
        now = timezone.now()
        lower = max(params.get("starts_after", now), now)
        upper = params.get("starts_before", lower + timedelta(days=31))
        if not lower < upper <= lower + timedelta(days=31):
            raise ValidationError({"starts_before": "Use an increasing availability window of at most 31 days."})
        occupied = Appointment.objects.filter(slot_id=OuterRef("pk"), status__in=ACTIVE_APPOINTMENT_STATUSES)
        affiliated = DoctorHospitalAffiliation.objects.filter(doctor_id=OuterRef("doctor_id"), hospital_id=OuterRef("hospital_id"), is_active=True)
        queryset = ConsultationSlot.objects.filter(is_active=True, starts_at__gt=lower, starts_at__lt=upper,
            doctor__in=public_doctors().values("pk"), hospital__in=public_hospitals().filter(booking_enabled=True).values("pk")).annotate(
                occupied=Exists(occupied)).filter(Exists(affiliated), occupied=False).select_related("doctor", "hospital")
        for field in ("doctor_id", "hospital_id"):
            if field in params:
                queryset = queryset.filter(**{field: params[field]})
        return queryset


class SlotManagementViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    lookup_value_regex = r"[1-9][0-9]{0,18}"
    permission_classes = [permissions.IsAuthenticated, BookingEnabled]
    serializer_class = ManagedSlotSerializer
    pagination_class = CarePagination
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return managed_slots(self.request.user).select_related("doctor", "hospital")

    def create(self, request):
        payload = SlotCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        slot = services.create_slot(request.user, **payload.validated_data)
        return Response(self.get_serializer(slot).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        payload = SlotActiveSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        slot = services.set_slot_active(request.user, pk, **payload.validated_data)
        return Response(self.get_serializer(slot).data)


class PatientAppointmentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    lookup_value_regex = r"[1-9][0-9]{0,18}"
    permission_classes = [permissions.IsAuthenticated, BookingEnabled]
    serializer_class = AppointmentSerializer
    pagination_class = CarePagination
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return Appointment.objects.filter(patient=self.request.user).select_related("slot__doctor", "slot__hospital")

    def create(self, request):
        payload = AppointmentCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        appointment, created = services.request_appointment(request.user, **payload.validated_data)
        return Response(self.get_serializer(appointment).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        payload = CancelSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        record = services.transition_appointment(request.user, pk, status="CANCELLED", patient_action=True, **payload.validated_data)
        return Response(self.get_serializer(record).data)

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        record = self.get_object()
        page = self.paginate_queryset(record.audits.select_related("appointment__slot__doctor"))
        return self.get_paginated_response(AppointmentAuditSerializer(page, many=True).data)


class ManagedAppointmentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    lookup_value_regex = r"[1-9][0-9]{0,18}"
    permission_classes = [permissions.IsAuthenticated, BookingEnabled]
    serializer_class = ManagedAppointmentSerializer
    pagination_class = CarePagination
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return managed_appointments(self.request.user).select_related("slot__doctor", "slot__hospital")

    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        payload = AppointmentTransitionSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        record = services.transition_appointment(request.user, pk, **payload.validated_data)
        return Response(self.get_serializer(record).data)

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        record = self.get_object()
        page = self.paginate_queryset(record.audits.select_related("appointment__slot__doctor"))
        return self.get_paginated_response(AppointmentAuditSerializer(page, many=True).data)


class HospitalBookingViewSet(viewsets.ViewSet):
    lookup_value_regex = r"[1-9][0-9]{0,18}"
    permission_classes = [permissions.IsAuthenticated, BookingEnabled]

    @action(detail=True, methods=["post"], url_path="booking")
    def booking(self, request, pk=None):
        payload = HospitalBookingSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        record = services.set_hospital_booking(request.user, pk, **payload.validated_data)
        return Response({"hospital_id": record.pk, "booking_enabled": record.booking_enabled, "revision": record.revision})
