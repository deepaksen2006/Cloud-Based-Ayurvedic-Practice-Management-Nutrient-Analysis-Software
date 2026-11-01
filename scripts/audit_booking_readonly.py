"""Read-only preservation metadata; never exports private patient fields or IDs."""
import hashlib
import json
import os
from pathlib import Path
import sys
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "vedaahar_backend.settings")
import django
django.setup()
from django.apps import apps
from django.db import connection, transaction
from django.db.models import Max

report = {"read_at_utc": datetime.now(timezone.utc).isoformat(), "vendor": connection.vendor, "directory_digests": {}, "private_metadata": {}}
with transaction.atomic():
    with connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        cursor.execute("SHOW transaction_read_only")
        report["transaction_read_only"] = cursor.fetchone()[0]
    available_tables = set(connection.introspection.table_names())
    for model in apps.get_models():
        label = model._meta.label
        if model._meta.app_label in ("community_care", "doctors") or label in ("auth.Permission", "auth.Group"):
            rows = list(model.objects.order_by("pk").values())
            report["directory_digests"][label] = {"count": len(rows), "sha256": hashlib.sha256(
                json.dumps(rows, sort_keys=True, default=str, ensure_ascii=True).encode()).hexdigest()}
            del rows
        elif model._meta.app_label in ("agentic_reports", "consultations"):
            if model._meta.db_table not in available_tables:
                report["private_metadata"][label] = {"table_exists": False}
                continue
            fields = {f.name for f in model._meta.concrete_fields}
            timestamps = [f for f in ("created_at", "updated_at", "started_at", "completed_at") if f in fields]
            report["private_metadata"][label] = {"count": model.objects.count(), **model.objects.aggregate(**{f: Max(f) for f in timestamps})}
    Hospital = apps.get_model("community_care.Hospital")
    report["target"] = Hospital.objects.filter(source_namespace="udaipur_hospitals", source_record_id="UDR-001").values(
        "verification_status", "revision", "booking_enabled", "location_status", "approved_location_id", "latitude", "longitude").get()
    report["enabled_hospital_count"] = Hospital.objects.filter(booking_enabled=True).count()
    with connection.cursor() as cursor:
        cursor.execute("SELECT app, name FROM django_migrations ORDER BY app, name")
        report["migration_history_sha256"] = hashlib.sha256(json.dumps(cursor.fetchall()).encode()).hexdigest()
print(json.dumps(report, indent=2, default=str))
