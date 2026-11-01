"""Read-only hashes of the known synthetic patients' clinical preference files."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ADB = Path(r"C:\Users\Care\AppData\Local\Android\Sdk\platform-tools\adb.exe")
SERIAL = "6dea27cd"


def read(path):
    proc = subprocess.run([str(ADB),"-s",SERIAL,"exec-out","run-as","com.vedamrit","cat",path],capture_output=True,timeout=10)
    if b"No such file" in proc.stdout+proc.stderr:
        return None
    if proc.returncode or not proc.stdout.lstrip().startswith(b"<?xml"):
        raise RuntimeError("Could not inspect the synthetic test preference file")
    return proc.stdout


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--output", required=True); args=parser.parse_args()
    run = Path((ROOT/"build/voice-phase6-current/path.txt").read_text(encoding="utf-8"))
    report = json.loads((run/"report.json").read_text(encoding="utf-8"))
    assert not report["live_database_used"] and report["postgres_port"] != 5432
    credentials = json.loads((run/"device-login.json").read_text(encoding="utf-8"))
    result = {"clinical_file_hashes":{}, "legacy_completion_flags":{}}
    for field in ("identifier","other_identifier"):
        assert credentials[field].startswith("phase6-") and credentials[field].endswith("@example.invalid")
        req = urllib.request.Request("http://127.0.0.1:8000/api/auth/login/",method="POST",
            data=json.dumps({"identifier":credentials[field],"password":credentials["password"]}).encode(),headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=10) as response: user_id=json.load(response)["user"]["id"]
        suffix=hashlib.sha256(("http://127.0.0.1:8000|"+str(user_id)).encode()).hexdigest()
        files={}
        for name in ("vedaahar_assessment_drafts","vedaahar_assessment_sync","vedaahar_prakriti_result","vedaahar_vikriti_result","vedaahar_agni_result"):
            raw=read("shared_prefs/"+name+"_patient_"+suffix+".xml")
            files[name]=hashlib.sha256(raw).hexdigest() if raw is not None else None
        result["clinical_file_hashes"][field]=files
    legacy=read("shared_prefs/vedaahaar_onboarding.xml")
    if legacy:
        result["legacy_completion_flags"]={n.attrib["name"]:n.attrib["value"] for n in ET.fromstring(legacy).findall("boolean")
            if n.attrib["name"] in ("is_logged_in","consent_completed","profile_completed","dosha_test_completed")}
    Path(args.output).write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__": main()
