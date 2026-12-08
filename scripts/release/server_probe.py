"""Real idle startup/readiness/SIGTERM shutdown against the owned test DB.

This verifies Waitress/Django behavior, not a particular Windows service manager.
"""
from pathlib import Path
import json,os,signal,socket,threading,time,urllib.request,urllib.error
from .common import ROOT,write_json
OUT=Path(os.environ['PHASE7_ROOT']);proof=json.loads((OUT/'postgres-owned.json').read_text())
assert os.environ['POSTGRES_DB']==proof['database'] and str(proof['port'])==os.environ['POSTGRES_PORT']!='5432'
with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
os.environ['VEDAMRIT_BIND_PORT']=str(port)
result={};errors=[]
def probe():
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));deadline=time.monotonic()+60
    try:
        while True:
            try:
                request=urllib.request.Request(f'http://127.0.0.1:{port}/health/ready/',headers={'Host':'release.vedamrit.test','X-Forwarded-Proto':'https','X-Forwarded-For':'198.51.100.7'})
                with opener.open(request,timeout=2) as response:
                    assert response.status==200 and json.load(response)=={'status':'ok'};break
            except OSError:
                assert time.monotonic()<deadline;time.sleep(.2)
        result['ready_via_validated_proxy']=True
        for path,headers,status in [('/api/profile/',{},401),('/api/auth/login/',{'X-Forwarded-Proto':'ftp'},400),('/health/live/',{'Host':'evil.example.invalid'},400)]:
            request=urllib.request.Request(f'http://127.0.0.1:{port}'+path,headers={'Host':'release.vedamrit.test','X-Forwarded-Proto':'https','X-Forwarded-For':'198.51.100.8',**headers})
            try:opener.open(request,timeout=3);raise AssertionError('Expected rejection')
            except urllib.error.HTTPError as exc:assert exc.code==status
        result['authorization_and_proxy_rejections']=True
    except BaseException as exc:errors.append(type(exc).__name__)
    finally:signal.raise_signal(signal.SIGTERM)
thread=threading.Thread(target=probe,daemon=True);thread.start()
from deployment.serve import main
main();thread.join(timeout=5)
result.update(idle_shutdown_returned=True,errors=errors,port=port,public_deployment=False,service_manager_tested=False)
write_json(OUT/'worker-lifecycle.json',result)
assert not errors
