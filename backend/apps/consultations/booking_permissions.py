from django.db.models import Q
from .models import ConsultationSlot, Appointment


def global_manager(user):
    return bool(user and user.is_authenticated and user.is_active and
                (user.is_superuser or user.has_perm("consultations.manage_appointments")))


def managed_slots(user):
    if global_manager(user):
        return ConsultationSlot.objects.all()
    if not user or not user.is_authenticated or not user.is_active:
        return ConsultationSlot.objects.none()
    # A directory role alone does not grant access to patient appointments.
    from apps.community_care.models import HospitalMembership
    hospitals = HospitalMembership.objects.filter(user=user, is_active=True, role="ADMIN").values("hospital_id")
    return ConsultationSlot.objects.filter(Q(doctor__user=user) | Q(hospital_id__in=hospitals))


def managed_appointments(user):
    return Appointment.objects.filter(slot__in=managed_slots(user))


def can_manage(user, doctor, hospital):
    if global_manager(user) or (user.is_active and doctor.user_id == user.pk):
        return True
    from apps.community_care.models import HospitalMembership
    return HospitalMembership.objects.filter(user=user, hospital=hospital, is_active=True, role="ADMIN").exists()
