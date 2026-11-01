"""Real concurrency/constraint tests; skipped outside an isolated PostgreSQL DB."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest import skipUnless
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import connection, connections, IntegrityError, transaction
from django.test import TransactionTestCase, override_settings
from rest_framework.exceptions import APIException

from apps.community_care import services as care, tests as fixture
from apps.doctors.models import DoctorProfile
from . import booking_services as booking
from .models import Appointment, AppointmentAudit, ConsultationSlot
from .test_booking import setup_fixtures


@skipUnless(connection.vendor == "postgresql", "PostgreSQL race tests require an isolated PostgreSQL test database")
@override_settings(BOOKING_API_ENABLED=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PostgreSQLBookingTests(TransactionTestCase):
    def setUp(self):
        if not connection.settings_dict["NAME"].startswith("test_booking_"):
            self.fail("Concurrency fixtures are restricted to the explicitly isolated test_booking_ database")
        setup_fixtures(self)

    def race(self, calls):
        barrier = Barrier(len(calls))
        def worker(call):
            connections.close_all()
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET statement_timeout = '10s'")
                    cursor.execute("SET lock_timeout = '8s'")
                barrier.wait(timeout=10)
                try:
                    return call()
                except APIException as error:
                    return ("conflict", error.status_code)
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            futures = [pool.submit(worker, call) for call in calls]
            return [future.result(timeout=25) for future in futures]

    def request(self, patient_id, key, slot_id=None):
        patient = get_user_model().objects.get(pk=patient_id)
        record, created = booking.request_appointment(patient, slot_id=slot_id or self.slot.pk, idempotency_key=key)
        return ("created" if created else "replay", record.pk)

    def test_two_patients_same_slot_exactly_one_winner(self):
        result = self.race([lambda: self.request(self.patient.pk, uuid4()), lambda: self.request(self.other.pk, uuid4())])
        self.assertEqual(sorted(x[0] for x in result), ["conflict", "created"])
        self.assertEqual(Appointment.objects.count(), 1)
        self.assertEqual(AppointmentAudit.objects.count(), 1)

    def test_concurrent_idempotent_requests_resolve_to_one_audit_and_appointment(self):
        key = uuid4()
        result = self.race([lambda: self.request(self.patient.pk, key), lambda: self.request(self.patient.pk, key)])
        self.assertEqual(sorted(x[0] for x in result), ["created", "replay"])
        self.assertEqual(result[0][1], result[1][1])
        self.assertEqual(AppointmentAudit.objects.count(), 1)

    def second_doctor_slot(self):
        doctor = care.create_doctor(self.admin, fixture.CareTests.doctor_values(
            full_name="Second isolated booking doctor", phone="9900000099", email="second-booking@example.test",
            bams_registration_number="BOOK-0099"), hospital_id=self.hospital.pk)
        care.transition(self.admin, DoctorProfile, doctor.pk, "SUBMIT", doctor.revision, "Synthetic second review")
        doctor.refresh_from_db()
        care.transition(self.admin, DoctorProfile, doctor.pk, "VERIFY", doctor.revision, "Synthetic independent credential review",
                        credential_review=fixture.CareTests.credential_review())
        return booking.create_slot(self.admin, doctor_id=doctor.pk, hospital_id=self.hospital.pk,
            starts_at=self.start, ends_at=self.start+timedelta(minutes=30), time_zone="Asia/Kolkata")

    def test_patient_cannot_concurrently_book_overlapping_different_doctors(self):
        other_slot = self.second_doctor_slot()
        result = self.race([lambda: self.request(self.patient.pk, uuid4()), lambda: self.request(self.patient.pk, uuid4(), other_slot.pk)])
        self.assertEqual(sorted(x[0] for x in result), ["conflict", "created"])
        self.assertEqual(Appointment.objects.count(), 1)

    def test_concurrent_overlapping_slot_creation_has_one_winner(self):
        start = self.start+timedelta(hours=2)
        def create():
            actor=get_user_model().objects.get(pk=self.clinician.pk)
            slot=booking.create_slot(actor, doctor_id=self.doctor.pk, hospital_id=self.hospital.pk,
                starts_at=start, ends_at=start+timedelta(minutes=30), time_zone="Asia/Kolkata")
            return ("created",slot.pk)
        result=self.race([create,create])
        self.assertEqual(sorted(x[0] for x in result),["conflict","created"])
        self.assertEqual(ConsultationSlot.objects.filter(starts_at=start).count(),1)

    def test_database_exclusions_and_unique_occupancy_reject_direct_conflicts(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ConsultationSlot.objects.create(doctor=self.doctor,hospital=self.hospital,starts_at=self.start,
                ends_at=self.start+timedelta(minutes=10),created_by=self.admin,updated_by=self.admin)
        record,_=booking.request_appointment(self.patient,slot_id=self.slot.pk,idempotency_key=uuid4())
        with self.assertRaises(IntegrityError), transaction.atomic():
            Appointment.objects.create(patient=self.other,slot=self.slot,starts_at=record.starts_at,ends_at=record.ends_at,idempotency_key=uuid4())
        other_slot=self.second_doctor_slot()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Appointment.objects.create(patient=self.patient,slot=other_slot,starts_at=record.starts_at,ends_at=record.ends_at,idempotency_key=uuid4())

    def test_racing_status_updates_share_revision_and_only_one_transition_wins(self):
        record,_=booking.request_appointment(self.patient,slot_id=self.slot.pk,idempotency_key=uuid4())
        def decide(status,reason):
            actor=get_user_model().objects.get(pk=self.manager.pk)
            updated=booking.transition_appointment(actor,record.pk,status=status,expected_revision=1,reason=reason)
            return ("updated",updated.status)
        result=self.race([lambda:decide("CONFIRMED","ACCEPTED"),lambda:decide("DECLINED","REQUEST_DECLINED")])
        self.assertEqual(sorted(x[0] for x in result),["conflict","updated"])
        self.assertEqual(AppointmentAudit.objects.count(),2)

    def test_adjacent_intervals_are_allowed_by_postgresql(self):
        adjacent=booking.create_slot(self.clinician,doctor_id=self.doctor.pk,hospital_id=self.hospital.pk,
            starts_at=self.slot.ends_at,ends_at=self.slot.ends_at+timedelta(minutes=30),time_zone="Asia/Kolkata")
        self.request(self.patient.pk,uuid4())
        self.request(self.patient.pk,uuid4(),adjacent.pk)
        self.assertEqual(Appointment.objects.count(),2)
