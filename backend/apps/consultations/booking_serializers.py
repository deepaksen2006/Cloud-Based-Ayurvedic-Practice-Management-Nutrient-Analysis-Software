import re
from rest_framework import serializers
from apps.community_care.serializers import StrictInput
from .models import ConsultationSlot, Appointment, AppointmentAudit


class OffsetDateTimeField(serializers.DateTimeField):
    def to_internal_value(self, value):
        if not isinstance(value, str) or not re.search(r"(?:Z|[+-]\d{2}:\d{2})$", value):
            raise serializers.ValidationError("Use an ISO 8601 timestamp with Z or an explicit UTC offset.")
        return super().to_internal_value(value)


class SlotCreateSerializer(StrictInput, serializers.Serializer):
    doctor_id = serializers.IntegerField(min_value=1, max_value=2**63-1)
    hospital_id = serializers.IntegerField(min_value=1, max_value=2**63-1)
    starts_at = OffsetDateTimeField()
    ends_at = OffsetDateTimeField()
    time_zone = serializers.CharField(max_length=64, default="Asia/Kolkata")


class SlotActiveSerializer(StrictInput, serializers.Serializer):
    is_active = serializers.BooleanField()
    expected_revision = serializers.IntegerField(min_value=1)


class PublicSlotSerializer(serializers.ModelSerializer):
    doctor_name = serializers.CharField(source="doctor.full_name", read_only=True)
    hospital_name = serializers.CharField(source="hospital.name", read_only=True)

    class Meta:
        model = ConsultationSlot
        fields = ["id", "doctor_id", "doctor_name", "hospital_id", "hospital_name", "starts_at", "ends_at", "time_zone", "capacity"]
        read_only_fields = fields


class ManagedSlotSerializer(PublicSlotSerializer):
    class Meta(PublicSlotSerializer.Meta):
        fields = PublicSlotSerializer.Meta.fields + ["is_active", "revision"]


class AvailabilityQuerySerializer(StrictInput, serializers.Serializer):
    doctor_id = serializers.IntegerField(min_value=1, max_value=2**63-1, required=False)
    hospital_id = serializers.IntegerField(min_value=1, max_value=2**63-1, required=False)
    starts_after = OffsetDateTimeField(required=False)
    starts_before = OffsetDateTimeField(required=False)
    page = serializers.IntegerField(required=False, min_value=1)
    page_size = serializers.IntegerField(required=False, min_value=1)


class AppointmentCreateSerializer(StrictInput, serializers.Serializer):
    slot_id = serializers.IntegerField(min_value=1, max_value=2**63-1)
    idempotency_key = serializers.UUIDField()


class CancelSerializer(StrictInput, serializers.Serializer):
    expected_revision = serializers.IntegerField(min_value=1)
    reason = serializers.ChoiceField(choices=["PATIENT_REQUEST", "SCHEDULE_CHANGE"], default="PATIENT_REQUEST")


class AppointmentTransitionSerializer(StrictInput, serializers.Serializer):
    expected_revision = serializers.IntegerField(min_value=1)
    status = serializers.ChoiceField(choices=Appointment.Status.choices)
    reason = serializers.ChoiceField(choices=AppointmentAudit.Reason.choices)


class AppointmentAuditSerializer(serializers.ModelSerializer):
    actor_role = serializers.SerializerMethodField()

    def get_actor_role(self, obj):
        if obj.actor_id == obj.appointment.patient_id:
            return "PATIENT"
        if obj.actor_id == obj.appointment.slot.doctor.user_id:
            return "DOCTOR"
        return "STAFF"

    class Meta:
        model = AppointmentAudit
        fields = ["id", "actor_role", "previous_status", "new_status", "reason", "revision", "timestamp"]
        read_only_fields = fields


class AppointmentSerializer(serializers.ModelSerializer):
    doctor_id = serializers.IntegerField(source="slot.doctor_id", read_only=True)
    hospital_id = serializers.IntegerField(source="slot.hospital_id", read_only=True)
    doctor_name = serializers.CharField(source="slot.doctor.full_name", read_only=True)
    hospital_name = serializers.CharField(source="slot.hospital.name", read_only=True)
    time_zone = serializers.CharField(source="slot.time_zone", read_only=True)

    class Meta:
        model = Appointment
        fields = ["id", "slot_id", "doctor_id", "doctor_name", "hospital_id", "hospital_name", "starts_at", "ends_at",
                  "time_zone", "status", "revision", "created_at", "updated_at"]
        read_only_fields = fields


class ManagedAppointmentSerializer(AppointmentSerializer):
    class Meta(AppointmentSerializer.Meta):
        fields = AppointmentSerializer.Meta.fields + ["patient_id"]
        read_only_fields = fields


class HospitalBookingSerializer(StrictInput, serializers.Serializer):
    enabled = serializers.BooleanField()
    expected_revision = serializers.IntegerField(min_value=1)
    readiness_confirmed = serializers.BooleanField(default=False)
    reason = serializers.CharField(min_length=10, max_length=1000, trim_whitespace=True)
