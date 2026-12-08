"""Synthetic disposable fixtures only; never enable booking in a live database."""
from datetime import timedelta
from datetime import datetime, timezone as datetime_timezone
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError as ModelValidationError
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.community_care import services as care
from apps.community_care import tests as fixture
from apps.community_care.models import Hospital, VerificationAudit
from apps.doctors.models import DoctorProfile
from . import booking_services as booking
from .models import ConsultationSlot, Appointment, AppointmentAudit


def setup_fixtures(obj):
    User = get_user_model()
    obj.admin = User.objects.create_superuser("booking-fixture-admin", "booking@example.test", "fixture-password")
    obj.patient = User.objects.create_user("booking-fixture-patient", password="fixture-password")
    obj.other = User.objects.create_user("booking-fixture-other", password="fixture-password")
    obj.clinician = User.objects.create_user("booking-fixture-clinician", password="fixture-password")
    obj.manager = User.objects.create_user("booking-fixture-manager", password="fixture-password")
    obj.reader = User.objects.create_user("booking-fixture-reader", password="fixture-password")
    obj.hospital = care.create_hospital(obj.admin, fixture.CareTests.hospital_data())
    obj.doctor = care.create_doctor(obj.admin, fixture.CareTests.doctor_values(), hospital_id=obj.hospital.pk, user=obj.clinician)
    for record in (obj.hospital, obj.doctor):
        care.transition(obj.admin, type(record), record.pk, "SUBMIT", record.revision, "Isolated synthetic submission")
        record.refresh_from_db()
        extra = {"credential_review": fixture.CareTests.credential_review()} if isinstance(record, DoctorProfile) else {}
        care.transition(obj.admin, type(record), record.pk, "VERIFY", record.revision, "Independent synthetic review", **extra)
        record.refresh_from_db()
    booking.set_hospital_booking(obj.admin, obj.hospital.pk, enabled=True, expected_revision=obj.hospital.revision,
                                 reason="Isolated fixture operational readiness", readiness_confirmed=True)
    obj.hospital.refresh_from_db()
    care.save_membership(obj.admin, {"hospital": obj.hospital, "user": obj.manager, "role": "ADMIN"})
    care.save_membership(obj.admin, {"hospital": obj.hospital, "user": obj.reader, "role": "STAFF"})
    obj.start = (timezone.now() + timedelta(days=2)).replace(microsecond=0)
    obj.slot = booking.create_slot(obj.clinician, doctor_id=obj.doctor.pk, hospital_id=obj.hospital.pk,
        starts_at=obj.start, ends_at=obj.start+timedelta(minutes=30), time_zone="Asia/Kolkata")


@override_settings(BOOKING_API_ENABLED=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class BookingTests(APITestCase):
    def setUp(self):
        setup_fixtures(self)

    def auth(self, user):
        self.client.force_authenticate(user)

    def book(self, user=None, key=None, slot=None):
        self.auth(user or self.patient)
        return self.client.post("/api/booking/appointments/", {"slot_id": (slot or self.slot).pk,
                                "idempotency_key": str(key or uuid4())}, format="json")

    def appointment(self):
        response = self.book()
        self.assertEqual(response.status_code, 201)
        return Appointment.objects.get(pk=response.data["id"])

    def transition(self, record, status, reason, user=None, revision=None, patient=False):
        self.auth(user or self.manager)
        record.refresh_from_db()
        url = f"/api/booking/{'' if patient else 'manage/'}appointments/{record.pk}/{'cancel' if patient else 'transition'}/"
        data = {"expected_revision": revision or record.revision, "reason": reason}
        if not patient:
            data["status"] = status
        return self.client.post(url, data, format="json")

    def test_public_availability_is_minimal_and_hides_occupied_slots(self):
        data = self.client.get("/api/booking/availability/").data
        self.assertEqual(data["count"], 1)
        for field in ("patient", "patient_id", "email", "phone", "created_by", "appointments"):
            self.assertNotIn(field, data["results"][0])
        self.appointment()
        self.assertEqual(self.client.get("/api/booking/availability/").data["count"], 0)

    def test_patient_scope_strict_inputs_and_no_patient_profile_creation(self):
        from apps.agentic_reports.models import PatientProfile
        count = PatientProfile.objects.count()
        self.auth(None)
        self.assertEqual(self.client.post("/api/booking/appointments/", {}, format="json").status_code, 401)
        record = self.appointment()
        self.assertEqual(PatientProfile.objects.count(), count)
        own = self.client.get(f"/api/booking/appointments/{record.pk}/").data
        self.assertNotIn("patient_id", own)
        self.auth(self.other)
        self.assertEqual(self.client.get("/api/booking/appointments/").data["count"], 0)
        for suffix in ("", "history/"):
            self.assertEqual(self.client.get(f"/api/booking/appointments/{record.pk}/{suffix}").status_code, 404)
        self.assertEqual(self.client.post(f"/api/booking/appointments/{record.pk}/cancel/", {"expected_revision":1}, format="json").status_code, 404)
        self.assertEqual(self.client.post("/api/booking/appointments/", {"slot_id": self.slot.pk,
            "idempotency_key": str(uuid4()), "patient_id": self.patient.pk}, format="json").status_code, 400)

    def test_double_booking_idempotency_and_key_reuse_after_cancellation(self):
        key = uuid4()
        first = self.book(key=key)
        repeat = self.book(key=key)
        self.assertEqual((first.status_code, repeat.status_code), (201, 200))
        self.assertEqual(first.data["id"], repeat.data["id"])
        self.assertEqual(AppointmentAudit.objects.count(), 1)
        self.assertEqual(self.book(user=self.other).status_code, 409)
        second_slot = booking.create_slot(self.clinician, doctor_id=self.doctor.pk, hospital_id=self.hospital.pk,
            starts_at=self.start+timedelta(hours=1), ends_at=self.start+timedelta(hours=2), time_zone="Asia/Kolkata")
        self.assertEqual(self.book(key=key, slot=second_slot).status_code, 409)
        record = Appointment.objects.get(pk=first.data["id"])
        self.assertEqual(self.transition(record, "CANCELLED", "PATIENT_REQUEST", user=self.patient, patient=True).status_code, 200)
        self.assertEqual(self.book(key=key).data["status"], "CANCELLED")
        self.assertEqual(self.book(user=self.other).status_code, 201)

    def test_current_eligibility_rechecked_for_each_request(self):
        mutations = [
            (Hospital, {"booking_enabled": False}), (Hospital, {"is_active": False, "booking_enabled": False}),
            (Hospital, {"verification_status": "PENDING", "booking_enabled": False}),
            (DoctorProfile, {"is_active": False}), (DoctorProfile, {"verification_status": "PENDING", "is_verified": False}),
        ]
        for model, values in mutations:
            with self.subTest(values=values), transaction.atomic():
                record = self.hospital if model is Hospital else self.doctor
                model.objects.filter(pk=record.pk).update(**values)
                self.assertEqual(self.book().status_code, 409)
                self.assertEqual(self.client.get("/api/booking/availability/").data["count"], 0)
                transaction.set_rollback(True)
        affiliation = self.doctor.care_affiliations.get()
        affiliation.is_active = False; affiliation.save()
        self.assertEqual(self.book().status_code, 409)

    def test_missing_credential_evidence_cannot_book(self):
        # Synthetic test-only audit removal simulates historical approval without review.
        VerificationAudit.objects.filter(record_type="DOCTOR", record_id=self.doctor.pk, action="VERIFY").delete()
        self.assertEqual(self.book().status_code, 409)

    def test_slot_must_be_active_and_in_future(self):
        with patch("apps.consultations.booking_services.timezone.now", return_value=self.slot.starts_at):
            self.assertEqual(self.book().status_code, 409)
        booking.set_slot_active(self.clinician, self.slot.pk, is_active=False, expected_revision=1)
        self.assertEqual(self.book().status_code, 409)

    def test_slot_boundaries_and_timezone_offsets(self):
        self.auth(self.clinician)
        payload = {"doctor_id":self.doctor.pk, "hospital_id":self.hospital.pk,
                   "starts_at":(self.start+timedelta(hours=2)).isoformat(),
                   "ends_at":(self.start+timedelta(hours=3)).isoformat(), "time_zone":"Asia/Kolkata"}
        self.assertEqual(self.client.post("/api/booking/manage/slots/", payload, format="json").status_code, 201)
        for values in ({"starts_at":"2027-01-01T12:00:00"}, {"time_zone":"Invalid/Zone"},
                       {"ends_at":payload["starts_at"]}, {"capacity":2}, {"ends_at":(self.start+timedelta(hours=9)).isoformat()}):
            self.assertEqual(self.client.post("/api/booking/manage/slots/", {**payload, **values}, format="json").status_code, 400)
        for offset in (timedelta(hours=-1), timedelta(days=366)):
            values = {**payload, "starts_at":(timezone.now()+offset).isoformat(), "ends_at":(timezone.now()+offset+timedelta(minutes=30)).isoformat()}
            self.assertEqual(self.client.post("/api/booking/manage/slots/", values, format="json").status_code, 400)

    def test_overlapping_slots_rejected_adjacent_slot_allowed_and_identity_immutable(self):
        self.auth(self.clinician)
        payload = {"doctor_id":self.doctor.pk, "hospital_id":self.hospital.pk,
            "starts_at":self.start.isoformat(), "ends_at":(self.start+timedelta(minutes=10)).isoformat()}
        self.assertEqual(self.client.post("/api/booking/manage/slots/", payload, format="json").status_code, 409)
        payload.update(starts_at=self.slot.ends_at.isoformat(), ends_at=(self.slot.ends_at+timedelta(minutes=30)).isoformat())
        self.assertEqual(self.client.post("/api/booking/manage/slots/", payload, format="json").status_code, 201)
        self.assertEqual(self.client.patch(f"/api/booking/manage/slots/{self.slot.pk}/", {"starts_at":payload["starts_at"]}, format="json").status_code, 400)

    def test_staff_and_directory_role_do_not_grant_private_appointment_access(self):
        record = self.appointment()
        self.reader.user_permissions.add(Permission.objects.get(content_type__app_label="community_care", codename="manage_directory"))
        for actor in (self.reader, self.other):
            self.auth(actor)
            self.assertEqual(self.client.get("/api/booking/manage/appointments/").data["count"], 0)
            self.assertEqual(self.client.get(f"/api/booking/manage/appointments/{record.pk}/").status_code, 404)
        for actor in (self.clinician, self.manager, self.admin):
            self.auth(actor)
            response = self.client.get(f"/api/booking/manage/appointments/{record.pk}/")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["patient_id"], self.patient.pk)
            self.assertNotIn("phone", response.data)

    def test_appointment_lifecycle_stale_revision_and_append_only_history(self):
        record = self.appointment()
        self.assertEqual(self.transition(record, "COMPLETED", "VISIT_COMPLETED").status_code, 409)
        self.assertEqual(self.transition(record, "CONFIRMED", "ACCEPTED", revision=99).status_code, 409)
        self.assertEqual(self.transition(record, "CONFIRMED", "ACCEPTED").status_code, 200)
        with patch("apps.consultations.booking_services.timezone.now", return_value=self.slot.ends_at):
            self.assertEqual(self.transition(record, "COMPLETED", "VISIT_COMPLETED").status_code, 200)
        self.assertEqual(self.transition(record, "CONFIRMED", "ACCEPTED").status_code, 409)
        self.auth(self.patient)
        history = self.client.get(f"/api/booking/appointments/{record.pk}/history/").data
        self.assertEqual([x["new_status"] for x in history["results"]], ["REQUESTED", "CONFIRMED", "COMPLETED"])
        self.assertNotIn("actor_id", history["results"][0])
        audit = record.audits.first()
        with self.assertRaises(ModelValidationError): audit.delete()
        with self.assertRaises(ModelValidationError): audit.save()

    def test_cancellation_deadline_terminal_status_and_unavailable_provider_cleanup(self):
        record = self.appointment()
        with patch("apps.consultations.booking_services.timezone.now", return_value=self.slot.starts_at):
            self.assertEqual(self.transition(record, "CANCELLED", "PATIENT_REQUEST", user=self.patient, patient=True).status_code, 409)
        DoctorProfile.objects.filter(pk=self.doctor.pk).update(is_active=False)
        self.assertEqual(self.transition(record, "CONFIRMED", "ACCEPTED").status_code, 409)
        self.assertEqual(self.transition(record, "CANCELLED", "PROVIDER_UNAVAILABLE").status_code, 200)
        self.assertEqual(self.transition(record, "CONFIRMED", "ACCEPTED").status_code, 409)

    def test_slot_cannot_be_disabled_while_occupied_and_capacity_is_database_enforced(self):
        self.appointment()
        self.auth(self.clinician)
        url=f"/api/booking/manage/slots/{self.slot.pk}/"
        self.assertEqual(self.client.patch(url, {"is_active":False,"expected_revision":1}, format="json").status_code, 409)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ConsultationSlot.objects.filter(pk=self.slot.pk).update(capacity=2)

    def test_activation_is_explicit_audited_and_revoked_by_identity_changes(self):
        self.auth(self.manager)
        url=f"/api/booking/admin/hospitals/{self.hospital.pk}/booking/"
        self.assertEqual(self.client.post(url, {"enabled":True,"expected_revision":self.hospital.revision,"reason":"Attempted activation"}, format="json").status_code, 403)
        care.update_record(self.admin, Hospital, self.hospital.pk, {"name":"Changed isolated identity"})
        self.hospital.refresh_from_db()
        self.assertFalse(self.hospital.booking_enabled)
        self.assertEqual(self.hospital.verification_status,"PENDING")
        self.auth(self.admin)
        self.assertEqual(self.client.post(url, {"enabled":True,"expected_revision":self.hospital.revision,
            "reason":"Unverified activation refused", "readiness_confirmed":True}, format="json").status_code, 400)

    def test_suspension_inactivation_and_partial_identity_save_disable_booking(self):
        for mode in ("inactive", "suspend", "partial"):
            with self.subTest(mode=mode), transaction.atomic():
                self.hospital.refresh_from_db()
                if mode=="inactive": care.update_record(self.admin, Hospital, self.hospital.pk, {"is_active":False})
                elif mode=="suspend": care.transition(self.admin, Hospital, self.hospital.pk,"SUSPEND",self.hospital.revision,"Isolated suspension")
                else:
                    self.hospital.name="Partial isolated edit"
                    self.hospital.save(update_fields=["name"])
                self.hospital.refresh_from_db()
                self.assertFalse(self.hospital.booking_enabled)
                transaction.set_rollback(True)

    def test_disabled_deployment_responds_without_accessing_new_tables(self):
        with override_settings(BOOKING_API_ENABLED=False):
            self.auth(None)
            self.assertEqual(self.client.get("/api/booking/availability/").data["count"], 0)
            self.auth(self.patient)
            self.assertEqual(self.client.get("/api/booking/appointments/").status_code, 503)

    def test_availability_filters_pagination_and_bounded_window(self):
        self.assertEqual(self.client.get(f"/api/booking/availability/?doctor_id={self.doctor.pk}&hospital_id={self.hospital.pk}&page_size=1").data["count"], 1)
        for query in ("doctor_id=bad", "starts_after=2027-01-01T01:00:00", "unknown=1"):
            self.assertEqual(self.client.get("/api/booking/availability/?"+query).status_code, 400)
        upper=(timezone.now()+timedelta(days=32)).isoformat().replace('+','%2B')
        self.assertEqual(self.client.get("/api/booking/availability/?starts_before="+upper).status_code, 400)
        self.auth(self.patient)
        self.assertEqual(self.client.get("/api/booking/appointments/not-a-number/").status_code, 404)

    def test_real_jwt_uses_authenticated_patient_and_rechecks_inactive_account(self):
        from apps.authentication.sessions import SessionRefreshToken as RefreshToken
        self.client.force_authenticate(None)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer "+str(RefreshToken.for_user(self.patient).access_token))
        result=self.client.post("/api/booking/appointments/",{"slot_id":self.slot.pk,"idempotency_key":str(uuid4())},format="json")
        self.assertEqual(result.status_code,201)
        self.assertEqual(Appointment.objects.get(pk=result.data["id"]).patient_id,self.patient.pk)
        # Stale active in-memory actor must not survive a current DB deactivation.
        get_user_model().objects.filter(pk=self.other.pk).update(is_active=False)
        self.auth(self.other)
        self.assertEqual(self.book(user=self.other).status_code,403)

    def test_inactive_selected_affiliation_is_hidden_even_with_other_verified_hospital(self):
        other=care.create_hospital(self.admin,fixture.CareTests.hospital_data(name="Other isolated hospital"))
        care.transition(self.admin,Hospital,other.pk,"SUBMIT",other.revision,"Synthetic hospital submission")
        other.refresh_from_db()
        care.transition(self.admin,Hospital,other.pk,"VERIFY",other.revision,"Synthetic independent hospital verification")
        care.save_affiliation(self.admin,{"doctor_id":self.doctor.pk,"hospital_id":other.pk,"fees":"0.00","consultation_mode":"IN_PERSON"})
        self.doctor.care_affiliations.filter(hospital=self.hospital).update(is_active=False)
        self.assertEqual(self.client.get("/api/care/doctors/").data["count"],1)
        self.assertEqual(self.client.get("/api/booking/availability/").data["count"],0)
        self.assertEqual(self.book().status_code,409)

    def test_explicit_offsets_handle_daylight_saving_fold_without_naive_time_guessing(self):
        self.auth(self.clinician)
        booking.set_slot_active(self.clinician,self.slot.pk,is_active=False,expected_revision=1)
        with patch("apps.consultations.booking_services.timezone.now",return_value=datetime(2026,10,30,tzinfo=datetime_timezone.utc)):
            result=self.client.post("/api/booking/manage/slots/",{
                "doctor_id":self.doctor.pk,"hospital_id":self.hospital.pk,"time_zone":"America/New_York",
                "starts_at":"2026-11-01T01:30:00-04:00","ends_at":"2026-11-01T01:30:00-05:00"},format="json")
        self.assertEqual(result.status_code,201)
        slot=ConsultationSlot.objects.get(pk=result.data["id"])
        self.assertEqual(slot.ends_at-slot.starts_at,timedelta(hours=1))
