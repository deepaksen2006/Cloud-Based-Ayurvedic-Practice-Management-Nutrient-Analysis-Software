"""Qualified backend checks on a fresh owned PostgreSQL cluster only."""
from pathlib import Path
import argparse,json,os,shutil,subprocess,sys,time
from .common import ROOT,DisposablePostgres,owned_output,run,write_json,sha256

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);parser.add_argument('--pg-bin',required=True)
    parser.add_argument('--ocr-source');parser.add_argument('--ocr-python');parser.add_argument('--tesseract')
    parser.add_argument('--rag-index');args=parser.parse_args();out=owned_output(args.out)
    assert sys.version_info[:3]==(3,13,18),'Use the locked security-patched CPython 3.13.18 environment.'
    result={}
    with DisposablePostgres(out,args.pg_bin) as pg:
        env=dict(pg.env,DJANGO_SETTINGS_MODULE='scripts.release.test_settings',RUN_AGENTIC_REAL_SMOKE='1')
        if args.ocr_source and args.ocr_python:
            env.update(VEDOCR_TEST_SOURCE=str(Path(args.ocr_source).resolve()),VEDOCR_TEST_PYTHON=str(Path(args.ocr_python).resolve()),
                VEDOCR_TEST_TESSERACT=str(Path(args.tesseract).resolve()))
        if args.rag_index:
            shutil.copytree(args.rag_index,out/'rag-index')
            env['AGENT_ENGINE_RAG_VECTORSTORE_DIR']=str(out/'rag-index')
        else:
            # Never let Chroma write to the configured/source index.
            env['AGENT_ENGINE_RAG_VECTORSTORE_DIR']=str(out/'missing-rag-index')
        env['AGENT_ENGINE_REPORT_DIR']=str(out/'agent-reports')
        commands=[('migration-plan',['migrate','--plan']),('migration-apply',['migrate','--noinput']),
            ('migration-drift',['makemigrations','--check','--dry-run']),('migration-status',['showmigrations','--plan'])]
        for name,command in commands:
            result[name]=run([sys.executable,'-B','manage.py',*command],out/(name+'.log'),env=env,cwd=ROOT/'backend')
            if result[name]:raise RuntimeError(name+' failed; inspect owned evidence.')
        result['migration-roundtrip']=run([sys.executable,'-B','-m','scripts.release.migration_roundtrip'],out/'migration-roundtrip.log',env=env,cwd=ROOT/'backend')
        if result['migration-roundtrip']:raise RuntimeError('Empty owned schema roundtrip failed.')
        labels=json.loads((ROOT/'scripts/release/backend-suites.json').read_text())
        result['django']=run([sys.executable,'-B','manage.py','test',*labels,'--noinput','--verbosity=2'],out/'django.log',env=env,cwd=ROOT/'backend',timeout=3600)
        # Run the approved standalone unit suites under pytest too; import-time
        # demonstration scripts are not test cases and are listed separately.
        agents=[label for label in labels if label.startswith('agent_engine.tests.')]
        result['agent-pytest']=run([sys.executable,'-B','-m','pytest',*[str(ROOT/'backend'/Path(*label.split('.')))+'.py' for label in agents],
            '-q','--junitxml='+str(out/'agent-tests.xml')],out/'agent-pytest.log',env=env,cwd=ROOT/'backend')
        release=dict(env,DJANGO_SETTINGS_MODULE='vedaahar_backend.release_settings',DJANGO_DEBUG='False',DJANGO_ALLOWED_HOSTS='release.vedamrit.test',
            AUTH_TRUSTED_PROXY_CIDRS='127.0.0.1/32',DJANGO_STATIC_ROOT=str(out/'static'),
            DOCTOR_CREDENTIAL_PRIVATE_ROOT=str(out/'release-doctor-private'),MEDICAL_DOCUMENT_PRIVATE_ROOT=str(out/'release-medical-private'))
        for path in ['release-doctor-private','release-medical-private']:(out/path).mkdir()
        result['deploy-check']=run([sys.executable,'-B','manage.py','check','--deploy','--fail-level','ERROR'],out/'deploy-check.log',env=release,cwd=ROOT/'backend')
        result['collectstatic']=run([sys.executable,'-B','manage.py','collectstatic','--noinput'],out/'collectstatic.log',env=release,cwd=ROOT/'backend')
        result['api-contract']=run([sys.executable,'-B','-m','scripts.release.api_contract'],out/'api-contract.log',env=release,cwd=ROOT/'backend')
        result['worker-lifecycle']=run([sys.executable,'-B','-m','scripts.release.server_probe'],out/'worker-lifecycle.log',env=release,cwd=ROOT/'backend',timeout=120)
        write_json(out/'backend-gates.json',result)
    result['owned_postgres_stopped']=json.loads((out/'postgres-owned.json').read_text())['stopped']
    write_json(out/'backend-gates.json',result)
    tests=json.loads((out/'django-tests.json').read_text()) if (out/'django-tests.json').exists() else {'skipped':1}
    return 0 if all(value==0 for key,value in result.items() if key!='owned_postgres_stopped') and not tests['skipped'] else 1

if __name__=='__main__':raise SystemExit(main())
