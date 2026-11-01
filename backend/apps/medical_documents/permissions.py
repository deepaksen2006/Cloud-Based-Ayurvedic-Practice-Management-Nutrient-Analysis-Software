from rest_framework.permissions import BasePermission


class IsPatientAccount(BasePermission):
    message = 'Patient account required.'

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active and not user.is_staff and
                    not user.is_superuser and not hasattr(user, 'doctor_profile') and
                    not user.care_memberships.filter(is_active=True).exists())
