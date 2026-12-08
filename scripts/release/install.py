"""Install a fully hashed platform lock into a new, isolated venv."""
from pathlib import Path
import argparse,json,re,subprocess,sys
from .common import ROOT,owned_output,clean_environment,run,sha256,write_json

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--scope',choices=['backend','voice-http','voice-inference','ocr','tools'],required=True)
    parser.add_argument('--python',required=True);parser.add_argument('--uv',required=True);parser.add_argument('--out',required=True)
    parser.add_argument('--name');args=parser.parse_args();out=owned_output(args.out)
    name=args.name or args.scope+'-runtime'
    if not re.fullmatch('[a-z0-9-]+',name):raise ValueError('Invalid owned environment name.')
    target=out/name
    if target.exists():raise ValueError('Refuse to install into an existing environment.')
    probe=subprocess.run([args.python,'-I','-c','import sys,json,platform; print(json.dumps([list(sys.version_info[:3]),platform.system(),platform.machine()]))'],capture_output=True,text=True,check=True)
    version,system,machine=json.loads(probe.stdout)
    toolchains=json.loads((ROOT/'release/toolchains.json').read_text())
    key={'ocr':'ocr_python','voice-inference':'voice_inference_python','voice-http':'voice_http_python'}.get(args.scope,'backend_python')
    expected=list(map(int,toolchains[key].split('.')))
    if version!=expected or system!='Windows' or machine.upper() not in ['AMD64','X86_64']:
        raise ValueError('This lock is qualified only for the documented Windows x64 interpreter.')
    suffix='311' if args.scope=='ocr' else ('314' if args.scope=='voice-inference' else '313');lock=ROOT/f'requirements/{args.scope}-win-py{suffix}.lock'
    env=clean_environment();env['UV_CACHE_DIR']=str(out/'uv-cache')
    code=run([args.uv,'venv','--python',args.python,target],out/(name+'-create.log'),env=env)
    python=target/'Scripts/python.exe'
    if code==0:code=run([args.uv,'pip','install','--python',python,'--require-hashes','--only-binary',':all:','-r',lock],out/(name+'-install.log'),env=env)
    check=run([args.uv,'pip','check','--python',python],out/(name+'-check.log'),env=env) if code==0 else None
    inventory=out/(name+'-packages.json')
    inventory_exit=None
    if check==0:
        result=subprocess.run([python,'-I','-c','import json,importlib.metadata as m; print(json.dumps({d.metadata["Name"]:d.version for d in m.distributions()},sort_keys=True,indent=2))'],capture_output=True,text=True,env=env)
        inventory_exit=result.returncode
        (out/(name+'-inventory-error.log')).write_text(result.stderr,encoding='utf8')
        if inventory_exit==0:
            json.loads(result.stdout)  # A truncated inventory cannot qualify.
            inventory.write_text(result.stdout,encoding='utf8')
    write_json(out/(name+'-installation.json'),{'scope':args.scope,'install_exit':code,'dependency_check_exit':check,
        'inventory_exit':inventory_exit,'python_version':version,'platform':system+'-'+machine,'lock_sha256':sha256(lock),'new_environment':True})
    return 0 if code==0 and check==0 and inventory_exit==0 else 1

if __name__=='__main__':raise SystemExit(main())
