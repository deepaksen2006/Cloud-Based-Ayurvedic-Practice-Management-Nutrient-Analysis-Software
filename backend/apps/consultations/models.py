from django.conf import settings
from django.db import models
from django.db.models import F, Q, Func, Value
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from datetime import timedelta

from apps.doctors.models import DoctorProfile


class Consultation(models.Model):
    patient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="patient_consultations")
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.CASCADE, related_name="doctor_consultations")
    symptoms = models.TextField()
    dosha_type = models.CharField(max_length=80)
    lifestyle_data = models.JSONField(default=dict, blank=True)
    existing_diet_plan = models.JSONField(default=dict, blank=True)
    consultation_notes = models.TextField(blank=True)
    wellness_advice = models.TextField(blank=True)
    follow_up_date = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.patient_id} with {self.doctor.full_name}"


ACTIVE_APPOINTMENT_STATUSES = ("REQUESTED", "CONFIRMED")


def interval():
    return Func(F("starts_at"), F("ends_at"), Value("[)"), function="TSTZRANGE", output_field=DateTimeRangeField())


class ConsultationSlot(models.Model):
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.PROTECT, related_name="consultation_slots")
    hospital = models.ForeignKey("community_care.Hospital", on_delete=models.PROTECT, related_name="consultation_slots")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    time_zone = models.CharField(max_length=64, default="Asia/Kolkata")
    capacity = models.PositiveSmallIntegerField(default=1, editable=False)
    is_active = models.BooleanField(default=True)
    revision = models.PositiveIntegerField(default=1, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_consultation_slots")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="updated_consultation_slots")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["starts_at", "id"]
        indexes = [models.Index(fields=["hospital", "doctor", "starts_at"], name="booking_slot_search_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(capacity=1), name="booking_slot_capacity_one"),
            models.CheckConstraint(condition=Q(ends_at__gte=F("starts_at") + timedelta(minutes=1)) & Q(ends_at__lte=F("starts_at") + timedelta(hours=4)), name="booking_slot_duration"),
            ExclusionConstraint(name="booking_doctor_slot_no_overlap", expressions=[("doctor", RangeOperators.EQUAL), (interval(), RangeOperators.OVERLAPS)], condition=Q(is_active=True)),
        ]


class Appointment(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "REQUESTED", "Requested"
        CONFIRMED = "CONFIRMED", "Confirmed"
        CANCELLED = "CANCELLED", "Cancelled"
        DECLINED = "DECLINED", "Declined"
        COMPLETED = "COMPLETED", "Completed"
        NO_SHOW = "NO_SHOW", "No show"

    patient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="appointments")
    slot = models.ForeignKey(ConsultationSlot, on_delete=models.PROTECT, related_name="appointments")
    # Server-copied immutable interval supports a patient-wide database exclusion.
    starts_at = models.DateTimeField(editable=False)
    ends_at = models.DateTimeField(editable=False)
    idempotency_key = models.UUIDField(editable=False)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.REQUESTED)
    revision = models.PositiveIntegerField(default=1, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        permissions = [("manage_appointments", "Manage appointments globally"), ("enable_hospital_booking", "Explicitly enable hospital booking")]
        indexes = [models.Index(fields=["patient", "starts_at"], name="booking_patient_time_idx")]
        constraints = [
            models.UniqueConstraint(fields=["patient", "idempotency_key"], name="booking_patient_idempotency"),
            models.UniqueConstraint(fields=["slot"], condition=Q(status__in=ACTIVE_APPOINTMENT_STATUSES), name="booking_single_active_slot"),
            models.CheckConstraint(condition=Q(status__in=["REQUESTED", "CONFIRMED", "CANCELLED", "DECLINED", "COMPLETED", "NO_SHOW"]), name="booking_valid_status"),
            models.CheckConstraint(condition=Q(ends_at__gt=F("starts_at")), name="booking_appointment_interval"),
            ExclusionConstraint(name="booking_patient_no_overlap", expressions=[("patient", RangeOperators.EQUAL), (interval(), RangeOperators.OVERLAPS)], condition=Q(status__in=ACTIVE_APPOINTMENT_STATUSES)),
        ]


class AppointmentAudit(models.Model):
    class Reason(models.TextChoices):
        REQUESTED = "REQUESTED", "Patient requested"
        ACCEPTED = "ACCEPTED", "Request accepted"
        PATIENT_REQUEST = "PATIENT_REQUEST", "Patient cancellation"
        SCHEDULE_CHANGE = "SCHEDULE_CHANGE", "Schedule change"
        PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE", "Provider unavailable"
        REQUEST_DECLINED = "REQUEST_DECLINED", "Request declined"
        VISIT_COMPLETED = "VISIT_COMPLETED", "Visit completed"
        PATIENT_ABSENT = "PATIENT_ABSENT", "Patient absent"
        ADMIN_CORRECTION = "ADMIN_CORRECTION", "Administrative correction"

    appointment = models.ForeignKey(Appointment, on_delete=models.PROTECT, related_name="audits")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="appointment_audits")
    previous_status = models.CharField(max_length=12, blank=True)
    new_status = models.CharField(max_length=12, choices=Appointment.Status.choices)
    reason = models.CharField(max_length=32, choices=Reason.choices)
    revision = models.PositiveIntegerField()
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["appointment", "revision"], name="booking_one_audit_per_revision")]

    def save(self, *args, **kwargs):
        if self.pk:
            from django.core.exceptions import ValidationError
            raise ValidationError("Appointment audits are append only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        from django.core.exceptions import ValidationError
        raise ValidationError("Appointment audits are append only.")
