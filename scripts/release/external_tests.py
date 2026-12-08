"""Execute copied external service tests without reading their local .env files."""
from pathlib import Path
import argparse,json,os,shutil,subprocess,sys
from .common import owned_output,write_json,sha256,clean_environment,run

def stage(source,out,scope):
    source=Path(source).resolve();target=out/(scope+'-source')
    if target.exists():
        manifest=json.loads((out/(scope+'-source.json')).read_text())['sha256']
        if not all(sha256(source/name)==digest==sha256(target/name) for name,digest in manifest.items()):
            raise ValueError('Existing external stage differs from recorded source.')
        return target
    target.mkdir();hashes={}
    # Include code and question-bank data, never local configs, caches, audio or patient documents.
    for prefix in (['voice_service','tests','backend'] if scope=='voice' else ['routers','services','tests']):
        for path in (source/prefix).rglob('*'):
            if path.is_file() and path.suffix in {'.py','.json','.cs'} and not any(part in {'__pycache__','storage','reports'} for part in path.parts):
                if prefix=='backend' and path.suffix=='.json' and path.name!='vedamrit_dosha_questions_bilingual.json':continue
                name=path.relative_to(source);dest=target/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(path,dest);hashes[name.as_posix()]=sha256(path)
    for name in (['pyproject.toml'] if scope=='voice' else ['main.py','config.py','schemas.py','requirements.txt']):
        shutil.copy2(source/name,target/name);hashes[name]=sha256(source/name)
    commit=subprocess.run(['git','-C',str(source),'rev-parse','HEAD'],capture_output=True,text=True)
    write_json(out/(scope+'-source.json'),{'commit':commit.stdout.strip() if commit.returncode==0 else None,
        'sha256':hashes,'copied_without_dotenv':True})
    return target

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);parser.add_argument('--source',required=True)
    parser.add_argument('--scope',choices=['voice','ocr'],required=True);parser.add_argument('--python',required=True);parser.add_argument('--tesseract')
    args=parser.parse_args();out=owned_output(args.out);source=stage(args.source,out,args.scope)
    env=clean_environment();env['PYTHONPATH']=str(source)
    if args.tesseract:env['TESSERACT_CMD']=str(Path(args.tesseract).resolve())
    # The runner records results; no mocking of missing runtimes or automatic skips.
    runner=out/(args.scope+'-unittest-runner.py')
    runner.write_text('''import unittest,json,sys,os
from pathlib import Path
suite=unittest.defaultTestLoader.discover("tests",pattern="test*.py",**({"top_level_dir":"."} if Path("tests/__init__.py").is_file() else {}))
result=unittest.TextTestRunner(verbosity=2).run(suite)
value={"tests":result.testsRun,"passed":result.testsRun-len(result.failures)-len(result.errors)-len(result.skipped),"failures":len(result.failures),"errors":len(result.errors),"skipped":len(result.skipped),"failure_ids":[t.id() for t,_ in result.failures],"error_ids":[t.id() for t,_ in result.errors],"skip_reasons":[{"id":t.id(),"reason":r} for t,r in result.skipped]}
Path(os.environ["EXTERNAL_RESULT"]).write_text(json.dumps(value,indent=2))
sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
''',encoding='utf8')
    env['EXTERNAL_RESULT']=str(out/(args.scope+'-tests.json'))
    code=run([args.python,'-B',runner],out/(args.scope+'-tests.log'),env=env,cwd=source)
    write_json(out/(args.scope+'-test-exit.json'),{'exit':code});return code

if __name__=='__main__':raise SystemExit(main())
