"""Release client -> controlled TLS -> production WSGI -> owned PostgreSQL."""
from pathlib import Path
import argparse,json,os,shutil,socket,subprocess,sys,time,urllib.request,xml.etree.ElementTree as ET
from .common import ROOT,owned_output,DisposablePostgres,run,write_json,FLAGS
from .android import gradle

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);parser.add_argument('--pg-bin',required=True)
    parser.add_argument('--workspace',required=True);parser.add_argument('--rag-index',required=True);parser.add_argument('--offline',action='store_true')
    args=parser.parse_args();out=owned_output(args.out);work=Path(args.workspace).resolve()
    assert sys.version_info[:3]==(3,13,18),'Release integration requires the patched CPython baseline.'
    assert work.name=='android-workspace' and work.parent.parent==ROOT/'build'
    results={};server=None
    with DisposablePostgres(out,args.pg_bin) as pg:
        env=dict(pg.env,DJANGO_SETTINGS_MODULE='vedaahar_backend.release_settings',DJANGO_DEBUG='False',
            DJANGO_ALLOWED_HOSTS='release.vedamrit.test',AUTH_TRUSTED_PROXY_CIDRS='127.0.0.1/32',DJANGO_STATIC_ROOT=str(out/'static'),
            DOCTOR_CREDENTIAL_PRIVATE_ROOT=str(out/'doctor-private'),MEDICAL_DOCUMENT_PRIVATE_ROOT=str(out/'medical-private'))
        for name in ['doctor-private','medical-private']:(out/name).mkdir()
        shutil.copytree(args.rag_index,out/'rag-index');env['AGENT_ENGINE_RAG_VECTORSTORE_DIR']=str(out/'rag-index')
        env['AGENT_ENGINE_REPORT_DIR']=str(out/'agent-reports')
        def command(tag,command,timeout=1800):
            code=run([sys.executable,'-B',*command],out/(tag+'.log'),env=env,cwd=ROOT/'backend',timeout=timeout)
            results[tag]=code;return code
        try:
            assert command('release-migrate',['manage.py','migrate','--noinput'])==0
            assert command('migration-roundtrip',['-m','scripts.release.migration_roundtrip'])==0
            assert command('release-deploy-check',['manage.py','check','--deploy','--fail-level','ERROR'])==0
            assert command('release-static',['manage.py','collectstatic','--noinput'])==0
            assert command('api-contract',['-m','scripts.release.api_contract'])==0
            assert command('worker-lifecycle',['-m','scripts.release.server_probe'],120)==0
            assert command('seed',['-m','scripts.release.seed'])==0
            assert command('tls-fixtures',['-m','scripts.release.tls_fixtures','--out',str(out)],180)==0
            with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
            env['VEDAMRIT_BIND_PORT']=str(port)
            with (out/'release-http.log').open('wb') as log:
                server=subprocess.Popen([sys.executable,'-B','-m','deployment.serve'],cwd=ROOT/'backend',env=env,
                    stdout=log,stderr=subprocess.STDOUT,creationflags=FLAGS)
            write_json(out/'release-server.json',{'pid':server.pid,'port':port,'debug':False,'rate_limits':True,'server':'Waitress','owner_database':pg.database})
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));deadline=time.monotonic()+60
            while True:
                try:
                    request=urllib.request.Request(f'http://127.0.0.1:{port}/health/ready/',headers={'Host':'release.vedamrit.test','X-Forwarded-Proto':'https','X-Forwarded-For':'198.51.100.7'})
                    with opener.open(request,timeout=2) as response:assert response.status==200;break
                except OSError:
                    assert server.poll() is None and time.monotonic()<deadline;time.sleep(.2)
            results['release-tests']=gradle(work,out,[':app:testReleaseUnitTest','--tests','com.example.vedaahar.network.ReleaseTransportSecurityTest',
                '--tests','com.example.vedaahar.network.ReleaseAuthenticationIntegrationTest','--tests','com.example.vedaahar.care.CandidateHospitalPhotosTest'],
                test_root=out,offline=args.offline,tag='release-tests')
            xmls=list((work/'app/build/test-results/testReleaseUnitTest').glob('TEST-*.xml'))
            target=out/'release-test-xml';target.mkdir()
            for path in xmls:shutil.copy2(path,target/path.name)
            rows=[ET.parse(path).getroot() for path in xmls]
            counts={key:sum(int(row.get(key,0)) for row in rows) for key in ['tests','failures','errors','skipped']}
            counts['passed']=counts['tests']-counts['failures']-counts['errors']-counts['skipped'];write_json(out/'release-tests.json',counts)
        finally:
            if server and server.poll() is None:
                subprocess.run(['taskkill','/PID',str(server.pid),'/T','/F'],capture_output=True,creationflags=FLAGS,timeout=30)
                server.wait(timeout=10)
            for path in [out/'release-fixtures.private.json',out/'tls/fixture.private.json',*list((out/'tls').glob('*.p12'))]:
                assert out in path.resolve().parents;path.unlink(missing_ok=True)
            write_json(out/'integration-gates.json',results)
    return 0 if results.get('release-tests')==0 and all(value==0 for value in results.values()) else 1

if __name__=='__main__':raise SystemExit(main())
