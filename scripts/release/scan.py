"""Pinned, redacted secret scanning and current vulnerability data. No auto-fix."""
from pathlib import Path
import argparse,hashlib,json,shutil,subprocess,urllib.request,zipfile
from .common import ROOT,clean_environment,owned_output,run,sha256,write_json

def source_files():
    # Include dirty/new source used by this build. Never inspect the configured
    # .env, local.properties, private exports, ignored runtimes or model data.
    roots=['app/src','backend/apps','backend/vedaahar_backend','backend/agent_engine','backend/deployment','scripts/release','requirements','release','.github','gradle']
    for name in roots:
        for path in (ROOT/name).rglob('*'):
            if path.is_file() and path.suffix in {'.py','.kt','.kts','.xml','.toml','.properties','.in','.lock','.yml','.yaml','.json','.conf','.cs','.example'}:
                if any(part in {'__pycache__','vectorstore','build','books','models'} for part in path.relative_to(ROOT).parts):continue
                yield path
    for name in ['app/build.gradle.kts','app/gradle.lockfile','settings-gradle.lockfile','build.gradle.kts','settings.gradle.kts',
        'gradle.properties','gradlew','gradlew.bat','gradle/wrapper/gradle-wrapper.jar','.python-version',
        'backend/requirements.txt','backend/security-constraints.txt','backend/agent_engine/data/demo_foods.csv']:
        yield ROOT/name

def fingerprint():
    return hashlib.sha256('\n'.join(sorted(path.relative_to(ROOT).as_posix()+':'+sha256(path) for path in set(source_files()))).encode()).hexdigest()

def gitleaks(out,external_sources=()):
    initial=fingerprint()
    policy=json.loads((ROOT/'release/scanner-tools.json').read_text())['gitleaks'];exe=out/'gitleaks.exe'
    if not exe.exists():
        with urllib.request.urlopen(policy['url'],timeout=60) as response:binary=response.read()
        assert hashlib.sha256(binary).hexdigest()==policy['archive_sha256']
        archive=out/'gitleaks.zip';archive.write_bytes(binary)
        with zipfile.ZipFile(archive) as bundle:exe.write_bytes(bundle.read('gitleaks.exe'))
    assert sha256(exe)==policy['executable_sha256']
    staging=out/'scan-source';staging.mkdir(exist_ok=False)
    for path in set(source_files()):
        target=staging/path.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
    external_hashes={}
    for source in external_sources:
        source=Path(source).resolve()
        if source.parent!=out.resolve() or source.name not in {'voice-source','ocr-source'}:
            raise ValueError('Scan only copied external source in this owned output.')
        manifest=json.loads((out/(source.name+'.json')).read_text())['sha256']
        for name,digest in manifest.items():
            path=(source/name).resolve()
            if source not in path.parents or not path.is_file() or sha256(path)!=digest:
                raise ValueError('External source differs from its staging manifest.')
            target=staging/'external'/source.name/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
            external_hashes[source.name+'/'+name]=digest
    code=run([exe,'dir',staging,'--redact=100','--no-banner','--report-format','json','--report-path',out/'secrets-redacted.json'],out/'secret-scan.log')
    report=out/'secrets-redacted.json'
    findings=json.loads(report.read_text(encoding='utf-8-sig')) if report.exists() else None
    assert fingerprint()==initial,'Release source changed while it was scanned.'
    write_json(out/'secret-scan.json',{'exit':code,'findings':len(findings) if findings is not None else None,'redacted':True,'source_fingerprint':initial,'external_files':external_hashes})
    return code

def audit(out,python):
    codes={}
    for scope,suffix in [('tools','313'),('backend','313'),('voice-http','313'),('voice-inference','314'),('ocr','311')]:
        lock=ROOT/f'requirements/{scope}-win-py{suffix}.lock'
        if not lock.exists():codes[scope]=None;continue
        code=run([python,'-m','pip_audit','--no-deps','--disable-pip','--strict','--progress-spinner','off','-r',lock,
            '-f','json','-o',out/(scope+'-audit.json')],out/(scope+'-audit.log'))
        codes[scope]=code
    write_json(out/'dependency-audit.json',codes);return 0 if all(value==0 for value in codes.values()) else 1

def maven(out,components):
    rows=[line.split('\t') for line in Path(components).read_text().splitlines() if line.strip()]
    queries=[{'package':{'name':name,'ecosystem':'Maven'},'version':version} for name,version in rows]
    request=urllib.request.Request('https://api.osv.dev/v1/querybatch',data=json.dumps({'queries':queries}).encode(),headers={'Content-Type':'application/json'},method='POST')
    with urllib.request.urlopen(request,timeout=60) as response:result=json.load(response)
    assert len(result['results'])==len(rows)
    findings=[{'name':name,'version':version,'advisories':value['vulns']} for (name,version),value in zip(rows,result['results']) if value.get('vulns')]
    write_json(out/'android-audit.json',{'components':len(rows),'findings':findings,'service':'https://api.osv.dev/v1/querybatch'})
    return 1 if findings else 0

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);parser.add_argument('--scope',choices=['secrets','python','maven'],required=True)
    parser.add_argument('--python');parser.add_argument('--components');parser.add_argument('--external-source',action='append',default=[])
    args=parser.parse_args();out=owned_output(args.out)
    if args.scope=='secrets':return gitleaks(out,args.external_source)
    if args.scope=='python':return audit(out,args.python)
    return maven(out,args.components)

if __name__=='__main__':raise SystemExit(main())
