from rest_framework.permissions import BasePermission


class IsDoctor(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_active and hasattr(request.user, "doctor_profile"))


class IsVerifiedDoctor(BasePermission):
    def has_permission(self, request, view):
        from apps.agentic_reports.review_integrity import verified_doctor
        return bool(request.user and request.user.is_authenticated and
                    verified_doctor(getattr(request.user, 'doctor_profile', None)))
