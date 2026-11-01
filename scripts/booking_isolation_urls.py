"""Never included in production URLconf. Attests the actual connected database."""
import os
from django.db import connection
from django.http import JsonResponse
from django.urls import path
from vedaahar_backend.urls import urlpatterns as application_urls


def assert_isolated():
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_database(), inet_server_port(), shobj_description(oid, 'pg_database') FROM pg_database WHERE datname=current_database()")
        name, port, marker = cursor.fetchone()
    expected = os.environ["BOOKING_ISOLATION_MARKER"]
    if (name != os.environ["POSTGRES_DB"] or not name.startswith("booking_e2e_")
            or str(port) != os.environ["POSTGRES_PORT"] or marker != "vedamrit-isolation:" + expected):
        raise RuntimeError("Database isolation attestation failed; refusing all requests")
    return {"marker": expected, "database": name, "live_database": False}


def attestation(request):
    return JsonResponse(assert_isolated())


class IsolationMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        assert_isolated()
        if request.headers.get("X-VedAmrit-Isolation-Marker") != os.environ["BOOKING_ISOLATION_MARKER"]:
            return JsonResponse({"detail": "Isolated test marker required."}, status=403)
        return self.get_response(request)


urlpatterns = [path("api/test-isolation/", attestation)] + application_urls
