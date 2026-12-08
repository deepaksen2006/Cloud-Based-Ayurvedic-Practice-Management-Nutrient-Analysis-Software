"""Provision patched interpreters/tooling in task-owned directories only."""
from pathlib import Path
import argparse,json,os,subprocess,sys,venv
from .common import ROOT,owned_output,clean_environment,run,write_json,sha256

def checked_run(command,log,*,env=None,timeout=1800):
    if run(command,log,env=env,timeout=timeout)!=0:
        raise RuntimeError('Provisioning stage failed; see its local log.')

def provision(out):
    """Fail before emitting a success manifest if any stage is incomplete."""
    try:
        return provision_checked(out)
    except (OSError,subprocess.TimeoutExpired,RuntimeError,ValueError) as error:
        # No inherited environment, command strings or credentials in failure metadata.
        write_json(out/'provision-failure.json',{'complete':False,'error_type':type(error).__name__,
            'reason':'Qualification failed; inspect the bounded stage logs.','configured_database_accessed':False})
        return 1

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);args=parser.parse_args()
    if Path(args.out).exists():raise ValueError('Provisioning requires a fresh output directory; preserve previous evidence.')
    out=owned_output(args.out)
    return provision(out)

def provision_checked(out):
    if sys.version_info[:3] not in [(3,14,10),(3,13,18)]:
        raise RuntimeError('Bootstrap with an independently provisioned patched Python 3.14.10 or 3.13.18.')
    bootstrap=out/'bootstrap'
    if bootstrap.exists():raise ValueError('Provisioning requires fresh task-owned environments.')
    venv.EnvBuilder(with_pip=True).create(bootstrap);python=bootstrap/'Scripts/python.exe'
    checked_run([python,'-m','pip','--isolated','install','--index-url','https://pypi.org/simple','--only-binary=:all:',
        '--require-hashes','-r',ROOT/'requirements/bootstrap-uv.lock'],out/'bootstrap-uv.log')
    uv=bootstrap/'Scripts/uv.exe';runtimes=out/'runtimes'
    # Serial bounded downloads avoid competing archive streams on constrained
    # qualification hosts. Preserve TLS validation and fail on any missing minor.
    download_env=clean_environment()
    download_env.update(UV_HTTP_TIMEOUT='180',UV_CONCURRENT_DOWNLOADS='1')
    for version in ('3.13.18','3.14.10','3.11.18'):
        checked_run([uv,'python','install','--no-config','--install-dir',runtimes,'--no-bin','--no-registry',version],
            out/('python-'+version+'-provision.log'),env=download_env,timeout=1200)
    backend=runtimes/'cpython-3.13.18-windows-x86_64-none/python.exe'
    tools=out/'tools-runtime'
    checked_run([uv,'venv','--python',backend,tools],out/'tools-venv.log')
    checked_run([uv,'pip','install','--python',tools/'Scripts/python.exe','--require-hashes','--only-binary',':all:',
        '-r',ROOT/'requirements/tools-win-py313.lock'],out/'tools-install.log')
    checked_run([uv,'pip','check','--python',tools/'Scripts/python.exe'],out/'tools-dependency-check.log')
    write_json(out/'provisioned.json',{'tools_python':str(tools/'Scripts/python.exe'),'backend_python':str(backend),
        'ocr_python':str(runtimes/'cpython-3.11.18-windows-x86_64-none/python.exe'),
        'worker_python':str(runtimes/'cpython-3.14.10-windows-x86_64-none/python.exe'),
        'global_installations_modified':False,'provider':'uv managed python-build-standalone; patched CPython minors, standard GIL builds',
        'bootstrap_lock_sha256':sha256(ROOT/'requirements/bootstrap-uv.lock'),
        'tools_lock_sha256':sha256(ROOT/'requirements/tools-win-py313.lock'),'tools_dependency_check_exit':0})
    return 0

if __name__=='__main__':raise SystemExit(main())
