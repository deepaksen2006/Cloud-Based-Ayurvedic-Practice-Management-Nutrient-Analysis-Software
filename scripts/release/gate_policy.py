"""Missing, skipped, stale or tampered mandatory evidence can never pass."""
from pathlib import Path
import hashlib,json

MANDATORY=('toolchains','python-installation','android-build','android-tests','release-tls','release-artifact',
    'django-tests','agent-tests','migrations','production-profile','worker-lifecycle','api-contract',
    'voice-http','voice-inference','ocr','live-ocr','python-vulnerabilities','android-vulnerabilities','secrets','gate-self-tests')

def test_status(result):
    if not isinstance(result,dict) or not isinstance(result.get('tests'),int) or result['tests']<=0:return 'incomplete'
    if any(result.get(key,0) for key in ('failures','errors','failed')):return 'failed'
    if result.get('skipped',0):return 'incomplete'
    if result.get('passed')!=result['tests']:return 'incomplete'
    return 'passed'

def summarize(gates,source_fingerprint,evidence_root):
    root=Path(evidence_root).resolve();result={}
    for name in MANDATORY:
        gate=gates.get(name)
        if not gate:result[name]={'status':'incomplete','reason':'Mandatory evidence is missing.'};continue
        status=gate.get('status')
        if status not in ('passed','failed','incomplete'):status='incomplete'
        reason=gate.get('reason','')
        if gate.get('source_fingerprint')!=source_fingerprint:status='incomplete';reason='Source fingerprint differs.'
        proofs=gate.get('evidence',[])
        if not proofs:status='incomplete';reason='No evidence files supplied.'
        for proof in proofs:
            path=(root/proof.get('path','')).resolve()
            if root not in path.parents or not path.is_file():status='incomplete';reason='Evidence is missing or outside the owned output.';break
            if hashlib.sha256(path.read_bytes()).hexdigest()!=proof.get('sha256'):status='incomplete';reason='Evidence checksum differs.';break
        result[name]={'status':status,'reason':reason}
    return {'release_gate_passed':all(value['status']=='passed' for value in result.values()),'gates':result,
        'counts':{state:sum(value['status']==state for value in result.values()) for state in ('passed','failed','incomplete')}}
