"""Warm selected real voice profiles sequentially, using synthetic tone/TTS only."""
from pathlib import Path
import argparse,json,os,sys
from .common import clean_environment,owned_output,write_json

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);parser.add_argument('--source',required=True)
    parser.add_argument('--worker-python',required=True);args=parser.parse_args();out=owned_output(args.out)
    source=Path(args.source).resolve();env=clean_environment();env['PYTHONPATH']=str(source)
    os.environ.clear();os.environ.update(env);sys.path.insert(0,str(source))
    from voice_service.registry import ProcessWorker
    rows=[]
    for profile in ['whisper_en','mms_hi','system_speech_en','indicconformer_hi']:
        worker=ProcessWorker(profile,str(Path(args.worker_python).resolve()))
        try:
            worker.start(180)
            rows.append({'profile':profile,'passed':True,'real_startup_warmup':True})
        except Exception as exc:
            rows.append({'profile':profile,'passed':False,'error_type':type(exc).__name__,'startup_diagnostic':worker.diagnostic})
        finally:worker.stop()
        write_json(out/'voice-models.json',{'tests':len(rows),'passed':sum(row['passed'] for row in rows),'failures':sum(not row['passed'] for row in rows),
            'errors':0,'skipped':0,'profiles':rows,'synthetic_only':True,'offline_only':True,'accuracy_qualified':False})
    return 0 if all(row['passed'] for row in rows) else 1

if __name__=='__main__':raise SystemExit(main())
