"""Narrow phone checks for the new synthetic Phase 8 patient only."""
import argparse
import hashlib
import json
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path
import httpx
from drive_voice_phase6 import adb, tree, open_control
from validate_phase8_gateway import credentials, OUT, run_info

NAMES=("vedaahar_assessment_drafts","vedaahar_assessment_sync","vedaahar_prakriti_result","vedaahar_vikriti_result","vedaahar_agni_result")


def partition(field="identifier"):
    value=credentials()
    with httpx.Client(base_url="http://127.0.0.1:8000",trust_env=False,timeout=10) as client:
        response=client.post("/api/auth/login/",json={"identifier":value[field],"password":value["password"]})
        assert response.status_code==200
        uid=response.json()["user"]["id"]
    return hashlib.sha256(("http://127.0.0.1:8000|"+str(uid)).encode()).hexdigest()


def files(field="identifier"):
    suffix=partition(field)
    result={}
    for name in NAMES:
        proc=subprocess.run(['C:/Users/Care/AppData/Local/Android/Sdk/platform-tools/adb.exe','-s','6dea27cd','exec-out','run-as','com.vedamrit',
            'cat','shared_prefs/'+name+'_patient_'+suffix+'.xml'],capture_output=True,timeout=10)
        if b'No such file' in proc.stdout+proc.stderr:
            result[name]=None
        else:
            assert proc.returncode==0 and proc.stdout.lstrip().startswith(b'<?xml')
            result[name]=proc.stdout
    return result


def inspect_turn(locale):
    nodes=list(tree().iter('node'))
    transcript=''
    for i,node in enumerate(nodes[:-1]):
        if node.attrib.get('text')=='Recognized transcript':
            transcript=nodes[i+1].attrib.get('text','')
    expected='I choose option two' if locale=='en' else 'विकल्प दो'
    clean=lambda text:text.lower().strip(' .।')
    values=files()
    draft=values[NAMES[0]]
    count=0
    if draft:
        count=sum(len(json.loads(n.text)) for n in ET.fromstring(draft).findall('string') if n.attrib['name'] in ('prakriti','vikriti','agni'))
    candidates=[n.attrib.get('text','') for n in nodes if n.attrib.get('text','').startswith('Confirm this answer:')]
    row={'locale':locale,'physical_microphone':True,'transcript_matches_requested_phrase':clean(transcript)==clean(expected),
         'transcript_characters':len(transcript),'candidate_present':len(candidates)==1,'confirmed_draft_count_before':count}
    assert row['transcript_matches_requested_phrase'] and row['candidate_present']
    assert count == (0 if locale=='en' else 1)
    open_control('Confirm answer')
    after=files()[NAMES[0]]
    values={n.attrib['name']:json.loads(n.text) for n in ET.fromstring(after).findall('string') if n.attrib['name'] in ('prakriti','vikriti','agni')}
    assert values['prakriti'][str(count+1)]=='B'
    assert sum(map(len,values.values()))==count+1
    row.update(confirmed_draft_count_after=count+1,canonical_option='B',only_explicit_confirmation_advanced=True)
    (OUT/('phone-'+locale+'.json')).write_text(json.dumps(row,indent=2),encoding='utf-8')
    print(json.dumps(row),flush=True)


def restart():
    before=files()
    adb('shell','am','force-stop','com.vedamrit')
    adb('shell','am','start','-n','com.vedamrit/com.example.vedaahar.MainActivity')
    open_control('Dosha Test');open_control('Voice Based Assessment')
    assert files()==before
    assert '2 of 53 answers confirmed' in {n.attrib.get('text') for n in tree().iter('node')}
    (OUT/'phone-restart.json').write_text(json.dumps({'confirmed_answers':2,'hashes_unchanged':True,'next_question':3}),encoding='utf-8')
    print('Force-stop/reopen restored 2 confirmed answers and question 3.',flush=True)


def resilience():
    before=files()
    report={}
    run,_=run_info()
    def events():
        return [json.loads(line) for line in (run/'request-timings.jsonl').read_text().splitlines()]
    def texts():return {n.attrib.get('text','') for n in tree().iter('node')}
    adb('reverse','--remove','tcp:8000')
    try:
        open_control('Play English question')
        # Status text is below the options in the production scroll layout.
        for _ in range(3):adb('shell','input','swipe','530','1900','530','650','250')
        for _ in range(16):
            if 'Voice processing is unavailable. Retry or use Type Instead.' in texts():break
        else:raise AssertionError('Network failure was not surfaced')
        assert files()==before
        report['physical_network_failure_visible_without_lost_answers']=True
    finally:
        adb('reverse','tcp:8000','tcp:8000')
    open_control('Retry')
    assert 'Tap Record to try again, or use Type Instead.' in texts()
    report['retry_clears_failure_without_committing']=True
    # Scroll back to the playback control; Retry was below the viewport.
    for _ in range(3):adb('shell','input','swipe','530','650','530','1900','250')
    previous=sum(r['path']=='/api/voice/synthesize/' and r['client']=='android' and r['status']==200 for r in events())
    open_control('Play English question')
    for _ in range(12):
        rows=events()
        if sum(r['path']=='/api/voice/synthesize/' and r['client']=='android' and r['status']==200 for r in rows)>previous:break
        time.sleep(.25)
    else:raise AssertionError('Restored gateway did not synthesize audio')
    open_control('Retry')  # Cancel playback without confirming or changing an answer.
    report['network_recovery_real_gateway_tts_200']=True
    report['playback_cancelled_via_retry']=True
    previous=sum(r['path']=='/api/voice/transcribe/' and r['client']=='android' for r in events())
    open_control('Record answer')
    time.sleep(1)
    assert any('Recording on this device.' in t for t in texts())
    open_control('Back to assessment selection')
    assert files()==before
    assert sum(r['path']=='/api/voice/transcribe/' and r['client']=='android' for r in events())==previous
    report['recording_navigation_cancel_no_upload_or_answer_change']=True
    (OUT/'phone-resilience.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('confirm-en','confirm-hi','restart','resilience'));a=parser.parse_args()
    if a.action=='restart':restart()
    elif a.action=='resilience':resilience()
    else:inspect_turn(a.action[-2:])
