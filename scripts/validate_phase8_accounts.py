"""Normal UI account switching; read-only checks of known synthetic partitions."""
import json
import subprocess
import time
import xml.etree.ElementTree as ET
import httpx
from drive_voice_phase6 import adb, open_control
from drive_phase8_validation import files, partition, NAMES
from validate_phase8_gateway import credentials, authenticated, OUT
import validate_phase7_onboarding_ui as ui


def prefs(name, field='identifier'):
    assert name in ('public_draft_pdf','vedaahar_agentic_plan','vedaahar_patient_profile')
    proc=subprocess.run(['C:/Users/Care/AppData/Local/Android/Sdk/platform-tools/adb.exe','-s','6dea27cd','exec-out','run-as','com.vedamrit',
        'cat','shared_prefs/'+name+'_patient_'+partition(field)+'.xml'],capture_output=True,timeout=10)
    if b'No such file' in proc.stdout+proc.stderr:return {}
    assert proc.returncode==0
    return {n.attrib['name']:n.text if n.tag=='string' else n.attrib['value'] for n in ET.fromstring(proc.stdout)}


def sync_record(values):
    return json.loads(ET.fromstring(values[NAMES[1]]).find("string[@name='record']").text)


def same_results(left, right):
    # Restoring JSONB through Retrofit/Gson can reorder keys; compare values.
    def decode(raw):
        if raw is None:return None
        return json.loads(ET.fromstring(raw).find("string[@name='latest_result']").text)
    return all(decode(left[name])==decode(right[name]) for name in NAMES[2:])


def wait_plan(field, plan):
    for _ in range(12):
        current=prefs('vedaahar_agentic_plan',field)
        if int(current.get('latest_plan_id','0'))==plan:return
        time.sleep(.5)
    raise AssertionError('Expected patient-specific plan was not restored')


def main():
    ui.PACKAGE='com.vedamrit'
    before=files();first=sync_record(before)
    assert first['status']=='SYNCED' and first['serverId']==2
    value=credentials()
    adb('shell','am','force-stop','com.vedamrit')
    adb('shell','am','start','-n','com.vedamrit/com.example.vedaahar.MainActivity')
    ui.wait_for('Your health journey starts here')
    assert same_results(files(),before)
    report={'complete_assessment_restart_preserved':True}
    ui.logout()
    ui.login({'identifier':value['other_identifier'],'password':value['password']})
    # May be rerun after a diagnostic interruption; do not reset completion.
    for _ in range(12):
        visible=ui.text_nodes()
        if 'Your data. Your health. Our priority.' in visible:
            report['other_patient_did_not_inherit_onboarding']=True
            ui.complete();break
        if 'Your health journey starts here' in visible:
            report['other_onboarding_already_completed_on_prior_attempt']=True
            break
    else:raise AssertionError('Other account did not finish login')
    assert prefs('vedaahar_patient_profile','other_identifier')['full_name']=='Phase Eight Contrast Patient'
    assert prefs('public_draft_pdf','other_identifier')=={}
    local=files('other_identifier')
    if all(local[name] is None for name in NAMES[2:]):
        report['other_patient_local_results_initially_absent']=True
    else:
        assert sync_record(local)['serverId']==1
    report['other_patient_did_not_inherit_pdf_reference']=True
    open_control('Personalised Diet')
    with httpx.Client(base_url='http://127.0.0.1:8000',trust_env=False,timeout=10) as client:
        headers={**authenticated(client,value,'other_identifier'),'X-VedAmrit-Draft-Preview':'1'}
        own=client.get('/api/agentic/plans/1/',headers=headers).json()
    if own['inputs_current']:
        wait_plan('other_identifier',1)
        report['other_patient_restored_own_plan']=True
    else:
        assert int(prefs('vedaahar_agentic_plan','other_identifier').get('latest_plan_id','0'))!=2
        report['other_stale_plan_withheld_after_onboarding_gender_normalization']=True
    second=sync_record(files('other_identifier'))
    assert second['serverId']==1 and second['status']=='SYNCED'
    report['other_patient_restored_own_assessment']=True
    # Return to Home, then use normal logout/login to the completed phone account.
    adb('shell','input','keyevent','4')
    ui.logout();ui.login(value);ui.wait_for('Your health journey starts here')
    assert prefs('vedaahar_patient_profile')['full_name']=='Phase Eight Synthetic Patient'
    open_control('Personalised Diet');wait_plan('identifier',2)
    after=files();restored=sync_record(after)
    assert restored['serverId']==first['serverId'] and restored['serverVersion']==first['serverVersion']
    assert json.loads(restored['raw'])==json.loads(first['raw'])
    assert same_results(after,before)
    public=json.loads(prefs('public_draft_pdf')['latest'])
    assert public['record']['planId']==2
    report.update(primary_patient_restored_own_plan_and_pdf_reference=True,canonical_results_unchanged=True,
        primary_assessment_id=2,primary_plan_id=2,other_assessment_id=1,other_plan_id=1)
    (OUT/'phone-accounts.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report),flush=True)


if __name__=='__main__':main()
