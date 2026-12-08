"""Fingerprint cached model bytes without loading models or downloading code."""
from pathlib import Path
import argparse,hashlib,json,os
from .common import ROOT,owned_output,write_json

MODELS=('sentence-transformers/all-MiniLM-L6-v2','Systran/faster-whisper-base.en','facebook/mms-tts-hin','ai4bharat/indic-conformer-600m-multilingual')
def digest(path):
    value=hashlib.sha256()
    with path.open('rb') as stream:
        while chunk:=stream.read(1024*1024):value.update(chunk)
    return value.hexdigest()

def inventory(cache):
    cache=Path(cache);result={}
    for model in MODELS:
        directory=cache/('models--'+model.replace('/','--'));ref=directory/'refs/main'
        revision=ref.read_text().strip() if ref.is_file() else None
        snapshot=directory/'snapshots'/revision if revision else None
        if not snapshot or not snapshot.is_dir():result[model]={'available':False};continue
        files={path.relative_to(snapshot).as_posix():{'bytes':path.stat().st_size,'sha256':digest(path)}
            for path in sorted(snapshot.rglob('*')) if path.is_file()}
        result[model]={'available':bool(files),'revision':revision,'files':files}
    return result

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);parser.add_argument('--cache')
    parser.add_argument('--write-observed-lock',action='store_true');args=parser.parse_args();out=owned_output(args.out)
    cache=Path(args.cache) if args.cache else Path(os.getenv('HF_HUB_CACHE') or Path(os.getenv('HF_HOME') or Path.home()/'.cache/huggingface')/'hub')
    current=inventory(cache);lock=ROOT/'release/model-assets.json'
    if args.write_observed_lock:
        write_json(lock,{'purpose':'Observed reproducibility inputs, not clinical/license/security approval. Provision immutable read-only cache matching these hashes.',
            'models':current})
    expected=json.loads(lock.read_text())['models'] if lock.exists() else None
    valid=expected==current and all(value['available'] for value in current.values())
    write_json(out/'model-assets.json',{'matches_observed_lock':expected==current,'all_required_cached':all(value['available'] for value in current.values()),
        'models':{name:{key:value for key,value in row.items() if key!='files'} for name,row in current.items()},'passed':valid})
    return 0 if valid else 1

if __name__=='__main__':raise SystemExit(main())
