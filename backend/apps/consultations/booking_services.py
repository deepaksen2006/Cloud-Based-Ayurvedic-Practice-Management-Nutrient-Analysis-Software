from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError

from apps.doctors.models import DoctorProfile
from apps.community_care.models import Hospital, DoctorHospitalAffiliation
from apps.community_care.views import public_doctors, public_hospitals
from apps.community_care.services import Conflict, check_revision, checked_save
from .models import ConsultationSlot, Appointment, AppointmentAudit, ACTIVE_APPOINTMENT_STATUSES
from .booking_permissions import can_manage


class BookingUnavailable(APIException):
    status_code = 503
    default_detail = "Appointment APIs are not enabled for this deployment."


def require_enabled():
    if not settings.BOOKING_API_ENABLED:
        raise BookingUnavailable()


def require_actor(actor):
    if not actor or not actor.is_authenticated or not actor.is_active:
        raise PermissionDenied("An active authenticated account is required.")


def locked_context(doctor_id, hospital_id):
    doctor = get_object_or_404(DoctorProfile.objects.select_for_update(), pk=doctor_id)
    hospital = get_object_or_404(Hospital.objects.select_for_update(), pk=hospital_id)
    affiliation = DoctorHospitalAffiliation.objects.select_for_update().filter(doctor=doctor, hospital=hospital).first()
    return doctor, hospital, affiliation


def eligible(doctor, hospital, affiliation):
    if (not hospital.booking_enabled or not public_hospitals().filter(pk=hospital.pk).exists()
            or not public_doctors().filter(pk=doctor.pk).exists()
            or affiliation is None or not affiliation.is_active):
        raise Conflict("Booking is not available for this doctor and hospital.")


def validate_interval(starts_at, ends_at, time_zone):
    if timezone.is_naive(starts_at) or timezone.is_naive(ends_at):
        raise ValidationError("Use explicit timezone offsets.")
    try:
        ZoneInfo(time_zone)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValidationError({"time_zone": "Use a valid IANA timezone."})
    now = timezone.now()
    if starts_at <= now or starts_at > now + timedelta(days=365):
        raise ValidationError({"starts_at": "Schedule between now and 365 days ahead."})
    if not timedelta(minutes=1) <= ends_at - starts_at <= timedelta(hours=4):
        raise ValidationError({"ends_at": "Slot duration must be between 1 minute and 4 hours."})


@transaction.atomic
def create_slot(actor, *, doctor_id, hospital_id, starts_at, ends_at, time_zone):
    require_enabled(); require_actor(actor)
    doctor, hospital, affiliation = locked_context(doctor_id, hospital_id)
    if not can_manage(actor, doctor, hospital):
        raise PermissionDenied("Only the assigned doctor or authorized appointment manager may schedule slots.")
    eligible(doctor, hospital, affiliation)
    validate_interval(starts_at, ends_at, time_zone)
    if ConsultationSlot.objects.filter(doctor=doctor, is_active=True, starts_at__lt=ends_at, ends_at__gt=starts_at).exists():
        raise Conflict("The doctor already has overlapping availability.")
    try:
        with transaction.atomic():
            return ConsultationSlot.objects.create(doctor=doctor, hospital=hospital, starts_at=starts_at, ends_at=ends_at,
                time_zone=time_zone, created_by=actor, updated_by=actor)
    except IntegrityError as error:
        raise Conflict("The doctor already has overlapping availability.") from error


@transaction.atomic
def set_slot_active(actor, pk, *, is_active, expected_revision):
    require_enabled(); require_actor(actor)
    from .booking_permissions import managed_slots
    snapshot = get_object_or_404(managed_slots(actor), pk=pk)
    doctor, hospital, affiliation = locked_context(snapshot.doctor_id, snapshot.hospital_id)
    slot = get_object_or_404(ConsultationSlot.objects.select_for_update(), pk=pk)
    if not can_manage(actor, doctor, hospital):
        raise PermissionDenied("Appointment management permission is required.")
    check_revision(slot, expected_revision)
    if slot.is_active == is_active:
        return slot
    if is_active:
        eligible(doctor, hospital, affiliation)
        validate_interval(slot.starts_at, slot.ends_at, slot.time_zone)
        if ConsultationSlot.objects.filter(doctor=doctor, is_active=True, starts_at__lt=slot.ends_at,
                                           ends_at__gt=slot.starts_at).exclude(pk=pk).exists():
            raise Conflict("The doctor already has overlapping availability.")
    elif slot.appointments.filter(status__in=ACTIVE_APPOINTMENT_STATUSES).exists():
        raise Conflict("Cancel or decline active appointments before disabling this slot.")
    slot.is_active = is_active
    slot.revision += 1
    slot.updated_by = actor
    try:
        with transaction.atomic():
            slot.save(update_fields=["is_active", "revision", "updated_by", "updated_at"])
    except IntegrityError as error:
        raise Conflict("The slot conflicts with existing availability.") from error
    return slot


@transaction.atomic
def request_appointment(actor, *, slot_id, idempotency_key):
    require_enabled(); require_actor(actor)
    # Serialize all requests by this patient, including retries for different slots.
    patient = get_user_model().objects.select_for_update(no_key=True).filter(pk=actor.pk).first()
    if patient is None or not patient.is_active:
        raise PermissionDenied("An active patient account is required.")
    existing = Appointment.objects.filter(patient=actor, idempotency_key=idempotency_key).first()
    if existing:
        if existing.slot_id != slot_id:
            raise Conflict("This idempotency key was already used for a different slot.")
        return existing, False
    snapshot = get_object_or_404(ConsultationSlot, pk=slot_id)
    doctor, hospital, affiliation = locked_context(snapshot.doctor_id, snapshot.hospital_id)
    slot = get_object_or_404(ConsultationSlot.objects.select_for_update(), pk=slot_id)
    eligible(doctor, hospital, affiliation)
    if not slot.is_active or slot.starts_at <= timezone.now():
        raise Conflict("This slot is no longer available.")
    if slot.appointments.filter(status__in=ACTIVE_APPOINTMENT_STATUSES).exists():
        raise Conflict("This slot is no longer available.")
    if Appointment.objects.filter(patient=actor, status__in=ACTIVE_APPOINTMENT_STATUSES,
                                  starts_at__lt=slot.ends_at, ends_at__gt=slot.starts_at).exists():
        raise Conflict("You already have an overlapping appointment.")
    try:
        with transaction.atomic():
            appointment = Appointment.objects.create(patient=actor, slot=slot, starts_at=slot.starts_at,
                ends_at=slot.ends_at, idempotency_key=idempotency_key)
            AppointmentAudit.objects.create(appointment=appointment, actor=actor, previous_status="",
                new_status=appointment.status, reason="REQUESTED", revision=1)
    except IntegrityError as error:
        raise Conflict("The slot or request conflicts with an existing appointment.") from error
    return appointment, True


@transaction.atomic
def transition_appointment(actor, pk, *, status, expected_revision, reason, patient_action=False):
    require_enabled(); require_actor(actor)
    from .booking_permissions import managed_appointments
    scope = Appointment.objects.filter(patient=actor) if patient_action else managed_appointments(actor)
    snapshot = get_object_or_404(scope, pk=pk)
    # Same lock order as creation: patient -> doctor -> hospital -> affiliation -> slot -> appointment.
    get_user_model().objects.select_for_update(no_key=True).get(pk=snapshot.patient_id)
    doctor, hospital, affiliation = locked_context(snapshot.slot.doctor_id, snapshot.slot.hospital_id)
    slot = ConsultationSlot.objects.select_for_update().get(pk=snapshot.slot_id)
    record = Appointment.objects.select_for_update().get(pk=pk)
    if not patient_action and not can_manage(actor, doctor, hospital):
        raise PermissionDenied("Appointment management permission is required.")
    check_revision(record, expected_revision)
    if patient_action and status != "CANCELLED":
        raise PermissionDenied("Patients may only cancel their own appointments.")
    allowed = {"REQUESTED": {"CONFIRMED", "DECLINED", "CANCELLED", "NO_SHOW"},
               "CONFIRMED": {"CANCELLED", "COMPLETED", "NO_SHOW"}}
    if status not in allowed.get(record.status, set()):
        raise Conflict("This appointment transition is not allowed.")
    now = timezone.now()
    if status in ("CANCELLED", "CONFIRMED") and record.starts_at <= now:
        raise Conflict("This action must occur before the appointment starts.")
    if status in ("COMPLETED", "NO_SHOW") and record.ends_at > now:
        raise Conflict("Record attendance only after the scheduled end.")
    reasons = {"CONFIRMED": {"ACCEPTED"}, "DECLINED": {"REQUEST_DECLINED", "PROVIDER_UNAVAILABLE"},
               "CANCELLED": {"PATIENT_REQUEST", "SCHEDULE_CHANGE"} if patient_action else {"PROVIDER_UNAVAILABLE", "SCHEDULE_CHANGE", "ADMIN_CORRECTION"},
               "COMPLETED": {"VISIT_COMPLETED"}, "NO_SHOW": {"PATIENT_ABSENT"}}
    if reason not in reasons[status]:
        raise ValidationError({"reason": "Use an allowed operational reason code for this transition."})
    if status == "CONFIRMED":
        eligible(doctor, hospital, affiliation)
        if not slot.is_active:
            raise Conflict("This slot has been disabled.")
    previous = record.status
    record.status = status
    record.revision += 1
    record.save(update_fields=["status", "revision", "updated_at"])
    AppointmentAudit.objects.create(appointment=record, actor=actor, previous_status=previous,
        new_status=status, reason=reason, revision=record.revision)
    return record


@transaction.atomic
def set_hospital_booking(actor, pk, *, enabled, expected_revision, reason, readiness_confirmed=False):
    require_enabled(); require_actor(actor)
    if not (actor.is_superuser or actor.has_perm("consultations.enable_hospital_booking")):
        raise PermissionDenied("Explicit hospital booking activation permission is required.")
    hospital = get_object_or_404(Hospital.objects.select_for_update(), pk=pk)
    check_revision(hospital, expected_revision)
    if enabled and (not readiness_confirmed or not public_hospitals().filter(pk=pk).exists()):
        raise ValidationError("Confirm operational readiness and complete the existing hospital verification workflow first.")
    if len(reason.strip()) < 10:
        raise ValidationError({"reason": "Record an operational justification of at least 10 characters."})
    if hospital.booking_enabled == enabled:
        return hospital
    hospital.booking_enabled = enabled
    return checked_save(hospital, actor, action="BOOKING_ENABLED" if enabled else "BOOKING_DISABLED", reason=reason)
