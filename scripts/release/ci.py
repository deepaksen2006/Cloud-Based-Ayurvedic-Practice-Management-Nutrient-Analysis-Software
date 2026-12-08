"""Run reproducible validation only. Missing prerequisites make the gate red.

No deployment/publish steps, no configured database access, no secret-bearing CLI
arguments. CI uses a fresh build/phase7-* output and ephemeral test signing only.
"""
from pathlib import Path
import argparse,json,os,shutil,subprocess,sys,xml.etree.ElementTree as ET
from .common import ROOT,owned_output,clean_environment,run,write_json,sha256
from .gate_policy import MANDATORY,summarize,test_status
from .scan import fingerprint

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--pg-bin',required=True)
    p.add_argument('--voice-source');p.add_argument('--ocr-source');p.add_argument('--ocr-python');p.add_argument('--worker-python')
    p.add_argument('--tesseract');p.add_argument('--rag-index');p.add_argument('--offline',action='store_true')
    args=p.parse_args()
    if Path(args.out).exists():raise ValueError('CI requires a fresh output directory.')
    out=owned_output(args.out);initial=fingerprint();gates={}
    sibling_uv=Path(sys.executable).parent/'uv.exe'
    uv=str(sibling_uv) if sibling_uv.is_file() else shutil.which('uv')
    def record(name,status,files,reason=''):
        proofs=[]
        for path in files:
            path=Path(path)
            if path.is_file() and out in path.resolve().parents:proofs.append({'path':path.relative_to(out).as_posix(),'sha256':sha256(path)})
        gates[name]={'status':status,'reason':reason,'evidence':proofs,'source_fingerprint':initial}
        write_json(out/'gate-evidence.json',gates)
    def step(tag,module,extra,python=sys.executable,timeout=3600):
        log=out/(tag+'.log')
        try:code=run([python,'-B','-m',module,*map(str,extra)],log,timeout=timeout)
        except (OSError,subprocess.TimeoutExpired):code=None
        write_json(out/(tag+'-exit.json'),{'exit':code});return code
    def json_test(name,path):
        path=Path(path)
        result=json.loads(path.read_text()) if path.exists() else {}
        record(name,test_status(result),[path])
    def unavailable(name,reason):
        note=out/(name+'-unavailable.json');write_json(note,{'reason':reason});record(name,'incomplete',[note],reason)
    try:
        version=subprocess.run([uv,'--version'],capture_output=True,text=True,check=True) if uv else None
        from .android import java_identity
        try:java=java_identity();java_error=None
        except (OSError,ValueError,subprocess.SubprocessError) as exc:java=None;java_error=str(exc)
        valid=sys.version_info[:3]==(3,13,18) and version and '0.13.7' in version.stdout and os.name=='nt' and java is not None
        write_json(out/'toolchains.json',{'backend_python':sys.version,'uv':version.stdout.strip() if version else None,'windows':os.name=='nt','java':java,'java_error':java_error})
        record('toolchains','passed' if valid else 'failed',[out/'toolchains.json'])
        if not valid:raise RuntimeError('Qualified toolchain unavailable.')
        step('provenance','scripts.release.provenance',['--out',out])
        installs={}
        for scope,python in [('backend',sys.executable),('voice-http',sys.executable),('ocr',args.ocr_python),('voice-inference',args.worker_python)]:
            if not python:installs[scope]=None;continue
            installs[scope]=step(scope+'-install','scripts.release.install',['--out',out,'--scope',scope,'--python',python,'--uv',uv])
        install_files=list(out.glob('*-runtime-installation.json'))
        record('python-installation','passed' if len(installs)==4 and all(code==0 for code in installs.values()) else 'incomplete',install_files)
        from .external_tests import stage
        staged={}
        for scope,source in [('voice',args.voice_source),('ocr',args.ocr_source)]:
            if source:staged[scope]=stage(source,out,scope)
        backend=out/'backend-runtime/Scripts/python.exe'
        if installs.get('backend')==0:
            backend_out=ROOT/'build'/(out.name+'-backend')
            arguments=['--out',backend_out,'--pg-bin',args.pg_bin]
            if staged.get('ocr') and installs.get('ocr')==0:arguments+=['--ocr-source',staged['ocr'],'--ocr-python',out/'ocr-runtime/Scripts/python.exe','--tesseract',args.tesseract]
            if args.rag_index:arguments+=['--rag-index',args.rag_index]
            step('backend','scripts.release.backend',arguments,backend)
            # Copy only validation output, never postgres data/private documents.
            target=out/'backend-evidence';target.mkdir()
            for path in backend_out.glob('*'):
                if path.is_file() and path.suffix in {'.json','.xml','.log'} and '.private.' not in path.name:shutil.copy2(path,target/path.name)
            json_test('django-tests',target/'django-tests.json')
            values=json.loads((target/'backend-gates.json').read_text()) if (target/'backend-gates.json').exists() else {}
            for gate,keys in [('migrations',['migration-plan','migration-apply','migration-drift','migration-status','migration-roundtrip']),('production-profile',['deploy-check','collectstatic']),('worker-lifecycle',['worker-lifecycle']),('api-contract',['api-contract'])]:
                record(gate,'passed' if keys and all(values.get(key)==0 for key in keys) else 'incomplete',[target/'backend-gates.json',target/(gate+'.json')])
            xml=target/'agent-tests.xml'
            if xml.exists():
                rows=list(ET.parse(xml).getroot().iter('testsuite'));r={key:sum(int(row.get(key,0)) for row in rows) for key in ['tests','failures','errors','skipped']};r['passed']=r['tests']-r['failures']-r['errors']-r['skipped']
                record('agent-tests',test_status(r),[xml])
            result=json.loads((target/'django-tests.json').read_text()) if (target/'django-tests.json').exists() else {}
            record('live-ocr','passed' if args.ocr_source and test_status(result)=='passed' else 'incomplete',[target/'django-tests.json'],'Live OCR must run without skips.')
        for scope,source,runtime in [('voice',args.voice_source,'voice-http'),('ocr',args.ocr_source,'ocr')]:
            if not source or installs.get(runtime)!=0:unavailable('voice-http' if scope=='voice' else 'ocr','Pinned external source/interpreter unavailable.');continue
            extra=['--out',out,'--scope',scope,'--source',source,'--python',out/(runtime+'-runtime/Scripts/python.exe')]
            if scope=='ocr':extra+=['--tesseract',args.tesseract]
            step(scope+'-tests','scripts.release.external_tests',extra)
            json_test('voice-http' if scope=='voice' else 'ocr',out/(scope+'-tests.json'))
        assets=step('model-assets','scripts.release.assets',['--out',out])
        if args.voice_source and installs.get('voice-inference')==0 and assets==0:
            step('voice-models','scripts.release.voice_probe',['--out',out,'--source',out/'voice-source','--worker-python',out/'voice-inference-runtime/Scripts/python.exe'],out/'voice-http-runtime/Scripts/python.exe')
            json_test('voice-inference',out/'voice-models.json')
        else:unavailable('voice-inference','Selected cached model revisions/native inference runtime are unavailable.')
        android_out=ROOT/'build'/(out.name+'-android')
        android_code=step('android','scripts.release.android',['--out',android_out,*(['--offline'] if args.offline else [])])
        target=out/'android-evidence';target.mkdir()
        for path in android_out.glob('*'):
            if path.is_file() and path.suffix in {'.json','.log','.tsv'}:shutil.copy2(path,target/path.name)
        record('android-build','passed' if android_code==0 else 'failed',[target/'android-build.json',out/'android.log'])
        json_test('android-tests',target/'debug-tests.json')
        if android_code==0:
            code=step('artifact','scripts.release.artifact',['--out',out,'--apk',android_out/'release-validation-unsigned.apk','--workspace',android_out/'android-workspace'])
            record('release-artifact','passed' if code==0 else 'failed',[out/'release-artifact.json',out/'artifact.log'])
        else:unavailable('release-artifact','A clean unsigned release build is required for inspection/test signing.')
        if android_code==0 and args.rag_index and installs.get('backend')==0 and assets==0:
            integration=ROOT/'build'/(out.name+'-integration')
            code=step('integration','scripts.release.integration',['--out',integration,'--pg-bin',args.pg_bin,'--workspace',android_out/'android-workspace','--rag-index',args.rag_index,*(['--offline'] if args.offline else [])],backend)
            target=out/'integration-evidence';target.mkdir()
            for path in integration.glob('*'):
                if path.is_file() and path.suffix in {'.json','.log'} and '.private.' not in path.name:shutil.copy2(path,target/path.name)
            json_test('release-tls',target/'release-tests.json')
        else:unavailable('release-tls','A clean Android build, backend and approved reference assets are mandatory.')
        code=step('python-scan','scripts.release.scan',['--out',out,'--scope','python','--python',sys.executable])
        record('python-vulnerabilities','passed' if code==0 else 'failed',[out/'dependency-audit.json',out/'python-scan.log'])
        components=android_out/'maven-components.tsv'
        if components.exists():
            code=step('android-scan','scripts.release.scan',['--out',out,'--scope','maven','--components',components]);record('android-vulnerabilities','passed' if code==0 else 'failed',[out/'android-audit.json',out/'android-scan.log'])
        else:unavailable('android-vulnerabilities','Resolved Maven dependency inventory unavailable.')
        external_scan=[item for source in staged.values() for item in ('--external-source',source)]
        code=step('secret-scan','scripts.release.scan',['--out',out,'--scope','secrets',*external_scan]);record('secrets','passed' if code==0 else 'failed',[out/'secret-scan.json',out/'secret-scan.log'])
        code=run([sys.executable,'-B','-m','unittest','scripts.release.test_gate_policy','scripts.release.test_release_hardening','-v'],out/'gate-self-tests.log')
        record('gate-self-tests','passed' if code==0 else 'failed',[out/'gate-self-tests.log'])
    finally:
        final=summarize(gates,fingerprint(),out);final.update(source_fingerprint=initial,configured_database_modified=False,deployed=False)
        write_json(out/'release-gate.json',final)
    return 0 if final['release_gate_passed'] else 1

if __name__=='__main__':raise SystemExit(main())
