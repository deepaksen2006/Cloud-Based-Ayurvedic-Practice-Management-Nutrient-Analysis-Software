"""Run booking tests in a NEW temporary loopback PostgreSQL cluster, never live DB.

Requires local PostgreSQL 18 binaries. Generates an ephemeral password, does not
print it, removes its initdb password file, and always stops its own cluster.
All generated cluster/test artifacts live under ignored build/booking-pg-*.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
pg_bin = Path(os.environ.get("BOOKING_TEST_PG_BIN", r"C:\Program Files\PostgreSQL\18\bin"))
for name in ("initdb.exe", "pg_ctl.exe"):
    if not (pg_bin/name).is_file():
        raise RuntimeError("Local PostgreSQL binaries unavailable; no live database fallback is permitted")
folder = root/"build"/("booking-pg-"+secrets.token_hex(6))
folder.mkdir(parents=True, exist_ok=False)
data = folder/"data"
password_file = folder/"init-password.txt"
password = secrets.token_urlsafe(36)
password_file.write_text(password+"\n", encoding="utf-8")
with socket.socket() as sock:
    sock.bind(("127.0.0.1",0))
    port = sock.getsockname()[1]
if port == 5432:
    raise RuntimeError("Refusing the standard live PostgreSQL port")
test_name="test_booking_"+secrets.token_hex(8)
settings_file=folder/"isolated_booking_settings.py"
settings_file.write_text('''from vedaahar_backend.settings import *
import os
assert DATABASES['default']['ENGINE']=='django.db.backends.postgresql'
assert DATABASES['default']['HOST']=='127.0.0.1'
assert DATABASES['default']['PORT']!='5432'
assert DATABASES['default']['NAME']=='postgres'
test_name=os.environ['BOOKING_ISOLATED_TEST_DB']
assert test_name.startswith('test_booking_')
DATABASES['default']['TEST']={'NAME':test_name}
''',encoding="utf-8")
flags=getattr(subprocess,"CREATE_NO_WINDOW",0)
def command(args, log):
    with log.open("ab") as out:
        return subprocess.run(args,stdout=out,stderr=subprocess.STDOUT,creationflags=flags).returncode
started=False
result={"started_at_utc":datetime.now(timezone.utc).isoformat(), "isolated_cluster":True,
        "loopback_only":True,"uses_live_credentials":False,"test_database_prefix":"test_booking_", "log_directory":str(folder.relative_to(root))}
try:
    code=command([str(pg_bin/"initdb.exe"),"-D",str(data),"-U","booking_test","--pwfile="+str(password_file),
                  "--auth-host=scram-sha-256","--auth-local=scram-sha-256","--encoding=UTF8","--no-locale"],folder/"bootstrap.log")
    password_file.unlink(missing_ok=True)
    if code:
        raise RuntimeError("Isolated initdb failed; see ignored bootstrap log. Live PostgreSQL was not used")
    code=command([str(pg_bin/"pg_ctl.exe"),"-D",str(data),"-l",str(folder/"server.log"),"-w","start","-o",
                  f"-h 127.0.0.1 -p {port} -c logging_collector=off -c log_statement=none"],folder/"bootstrap.log")
    if code:
        raise RuntimeError("Isolated cluster did not start; no live PostgreSQL fallback")
    started=True
    env=dict(os.environ, DJANGO_DATABASE_ENGINE="postgresql", POSTGRES_HOST="127.0.0.1", POSTGRES_PORT=str(port),
        POSTGRES_DB="postgres", POSTGRES_USER="booking_test", POSTGRES_PASSWORD=password,
        DJANGO_SETTINGS_MODULE="isolated_booking_settings", BOOKING_ISOLATED_TEST_DB=test_name,
        PYTHONPATH=str(folder)+os.pathsep+str(root/"backend"))
    # Ensure Django's --noinput can never replace any pre-existing test database.
    import psycopg2
    with psycopg2.connect(host="127.0.0.1",port=port,dbname="postgres",user="booking_test",password=password) as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname=%s)",[test_name])
            if cursor.fetchone()[0]:
                raise RuntimeError("Isolated test database unexpectedly exists; refusing to reuse or reset it")
    modules=["apps.consultations.test_booking","apps.consultations.test_booking_postgres", "apps.community_care.test_migrations"]
    with (root/"build/booking-postgres-tests.txt").open("wb") as log:
        child=subprocess.run([sys.executable,"manage.py","test",*modules,"--noinput","--verbosity=2"],cwd=root/"backend",
            env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=flags)
    result["test_exit_code"]=child.returncode
finally:
    password_file.unlink(missing_ok=True)
    if started:
        result["cluster_stop_exit_code"]=command([str(pg_bin/"pg_ctl.exe"),"-D",str(data),"-w","stop","-m","fast"],folder/"bootstrap.log")
    result["finished_at_utc"]=datetime.now(timezone.utc).isoformat()
    (root/"build/booking-postgres-run.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(json.dumps(result,indent=2))
sys.exit(result.get("test_exit_code",1) or result.get("cluster_stop_exit_code",0))
