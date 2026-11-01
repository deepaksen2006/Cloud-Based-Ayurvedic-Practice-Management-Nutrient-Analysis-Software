from rest_framework.routers import DefaultRouter
from .booking_views import AvailabilityViewSet, PatientAppointmentViewSet, SlotManagementViewSet, ManagedAppointmentViewSet, HospitalBookingViewSet

router = DefaultRouter()
router.register("availability", AvailabilityViewSet, basename="booking-availability")
router.register("appointments", PatientAppointmentViewSet, basename="booking-patient")
router.register("manage/slots", SlotManagementViewSet, basename="booking-slot")
router.register("manage/appointments", ManagedAppointmentViewSet, basename="booking-management")
router.register("admin/hospitals", HospitalBookingViewSet, basename="booking-hospital")
urlpatterns = router.urls
