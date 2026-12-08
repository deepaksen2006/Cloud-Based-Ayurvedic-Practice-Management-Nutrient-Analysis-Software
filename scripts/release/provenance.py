"""Non-secret dependency/tool/source identities for a release validation run."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,json,re,subprocess,sys,xml.etree.ElementTree as ET
from .common import ROOT,owned_output,sha256,write_json
from .scan import fingerprint

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);args=parser.parse_args();out=owned_output(args.out)
    inputs={}
    for path in [*sorted((ROOT/'requirements').glob('*.lock')),ROOT/'app/gradle.lockfile',ROOT/'settings-gradle.lockfile',
        ROOT/'gradle/verification-metadata.xml',ROOT/'gradle/wrapper/gradle-wrapper.jar',ROOT/'gradle/wrapper/gradle-wrapper.properties',
        ROOT/'release/toolchains.json',ROOT/'release/scanner-tools.json',ROOT/'release/model-assets.json']:
        if path.is_file():inputs[path.relative_to(ROOT).as_posix()]={'sha256':sha256(path),'bytes':path.stat().st_size}
    head=subprocess.run(['git','rev-parse','HEAD'],cwd=ROOT,capture_output=True,text=True,check=True).stdout.strip()
    value={'captured_utc':datetime.now(timezone.utc).isoformat(),'head':head,'dirty_source_fingerprint':fingerprint(),
        'python':sys.version,'inputs':inputs,'configured_database_modified':False,'deployed':False}
    write_json(out/'build-provenance.json',value);return 0

if __name__=='__main__':raise SystemExit(main())
