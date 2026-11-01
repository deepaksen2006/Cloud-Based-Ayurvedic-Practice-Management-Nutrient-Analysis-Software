"""Install/run isolated APK; transfer synthetic bootstrap through stdin, never argv."""
import json
from pathlib import Path
import subprocess
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
RUN = Path((ROOT/'build/booking-readiness-current/path.txt').read_text())
for _ in range(240):
    REPORT = json.loads((RUN/'report.json').read_text())
    if REPORT['stage'] in ('ready-for-oneplus', 'stopped'):
        break
    time.sleep(.5)
assert REPORT['stage'] == 'ready-for-oneplus' and REPORT['database'] == 'booking_e2e_'+REPORT['marker']
ADB = Path.home()/'AppData/Local/Android/Sdk/platform-tools/adb.exe'
APP = 'com.vedamrit.bookingtest'
PREFIX = [str(ADB), '-s', '6dea27cd']
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def adb(*args, data=None, check=True):
    return subprocess.run(PREFIX+list(args), input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          creationflags=FLAGS, check=check)


port = str(REPORT['http_port'])
adb('reverse', 'tcp:'+port, 'tcp:'+port)
for apk in ['app/build/outputs/apk/debug/app-debug.apk','app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk']:
    if apk.endswith('debug/app-debug.apk'):
        with zipfile.ZipFile(ROOT/apk) as archive:
            built = json.loads(archive.read('assets/booking-isolation.json'))
        assert built['marker'] == REPORT['marker']
        assert built['base'] == f'http://127.0.0.1:{port}/'
        metadata = json.loads((ROOT/'app/build/outputs/apk/debug/output-metadata.json').read_text())
        assert metadata['applicationId'] == APP
    adb('install','-r',str(ROOT/apk))
adb('shell','run-as',APP,'mkdir','-p','files')
for name in ['offline-ready','offline-active','offline-observed','online-again','real-booking-passed']:
    adb('shell','run-as',APP,'rm','-f','files/'+name)
bootstrap = RUN/'device-bootstrap.json'
adb('shell','run-as',APP,'sh','-c',"'cat > files/booking-bootstrap.json'", data=bootstrap.read_bytes())
offline_removed = False
offline_restored = False
with (RUN/'oneplus-real.log').open('wb') as log:
    proc = subprocess.Popen(PREFIX+['shell','am','instrument','-w','-r','-e','class',
        'com.example.vedaahar.booking.RealBookingIntegrationTest',APP+'.test/androidx.test.runner.AndroidJUnitRunner'],
        stdout=log,stderr=subprocess.STDOUT,creationflags=FLAGS)
    deadline = time.monotonic()+300
    try:
        while proc.poll() is None and time.monotonic()<deadline:
            def exists(name):
                return adb('shell','run-as',APP,'test','-f','files/'+name,check=False).returncode == 0
            if not offline_removed and exists('offline-ready'):
                adb('reverse','--remove','tcp:'+port)
                adb('shell','run-as',APP,'touch','files/offline-active')
                offline_removed=True
            if offline_removed and not offline_restored and exists('offline-observed'):
                adb('reverse','tcp:'+port,'tcp:'+port)
                adb('shell','run-as',APP,'touch','files/online-again')
                offline_restored=True
            time.sleep(.5)
        if proc.poll() is None:
            proc.terminate()
    finally:
        adb('reverse','tcp:'+port,'tcp:'+port,check=False)
        adb('shell','run-as',APP,'rm','-f','files/booking-bootstrap.json',check=False)
output = (RUN/'oneplus-real.log').read_text(errors='replace')
passed = (adb('shell','run-as',APP,'test','-f','files/real-booking-passed',check=False).returncode == 0
          and 'OK (1 test)' in output and 'FAILURES!!!' not in output)
if passed:
    bootstrap.unlink(missing_ok=True)
result={'real_postgresql_device_test_passed':passed,'usb_offline_exercised':offline_removed,
        'usb_forward_restored':offline_restored,'application_id':APP,'synthetic_only':True}
(RUN/'oneplus-result.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
raise SystemExit(0 if passed else 1)
