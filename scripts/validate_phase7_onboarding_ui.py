"""Real isolated-app onboarding matrix against the existing disposable Django DB.

Creates TWO NEW synthetic auth/profile fixtures only. Never opens assessment,
answers questions, clears app data, prints credentials or reads other patients.
"""
import json
from pathlib import Path
import secrets
import shlex
import time
from uuid import uuid4
import httpx
import psutil
from drive_voice_phase6 import adb, tree, tap_node

ROOT=Path(__file__).resolve().parents[1]
PACKAGE="com.vedamrit.stabilizationtest"


def snapshot():
    root=tree()
    packages={n.attrib.get("package") for n in root.iter("node")}
    if PACKAGE not in packages:
        raise RuntimeError("The isolated app is not visible; unlock the phone without entering real patient data")
    return root


def text_nodes():
    return {n.attrib.get("text","") for n in snapshot().iter("node")}


def click(label):
    nodes=[n for n in snapshot().iter("node") if n.attrib.get("text")==label or n.attrib.get("content-desc")==label]
    if not nodes: raise LookupError("Expected test control is not visible")
    tap_node(nodes[-1])


def open_control(label):
    for i in range(8):
        try:
            click(label); return
        except LookupError:
            if i==7: raise
            adb("shell","input","swipe","530","1900","530","650","350")


def wait_for(label):
    for _ in range(12):
        if label in text_nodes(): return
    raise RuntimeError("Expected onboarding destination did not appear")


def login(fixture):
    open_control("Join as a Patient")
    fields=[n for n in snapshot().iter("node") if "EditText" in n.attrib.get("class","")]
    assert len(fields)==2
    for node,value in zip(fields,(fixture["identifier"],fixture["password"])):
        tap_node(node)
        adb("shell","input","keycombination","113","29")
        adb("shell","input","text",shlex.quote(value))
    adb("shell","input","keyevent","4")
    click("Login")


def logout():
    click("Profile")
    open_control("Logout")
    click("Logout")  # Normal confirmation dialog.


def complete():
    wait_for("Your data. Your health. Our priority.")
    open_control("I Agree & Continue →")
    wait_for("Complete Your Patient Profile")
    open_control("Save and Continue")
    wait_for("Your health journey starts here")


def main():
    pids=[c.pid for c in psutil.net_connections(kind="tcp") if c.status=="LISTEN" and c.laddr.ip=="127.0.0.1" and c.laddr.port==8000]
    assert len(pids)==1
    env=psutil.Process(pids[0]).environ()
    assert env["VEDAMRIT_SKIP_ENV_FILE"]=="1" and env["POSTGRES_DB"].startswith("voice_phase6_")
    assert env["POSTGRES_HOST"]=="127.0.0.1" and env["POSTGRES_PORT"]!="5432"
    client=httpx.Client(base_url="http://127.0.0.1:8000",trust_env=False,timeout=15)
    fixtures=[]
    for label in ("First","Second"):
        fixture={"identifier":"phase7-"+uuid4().hex+"@example.invalid","password":secrets.token_urlsafe(24)+"Aa7!"}
        response=client.post("/api/auth/register/",json=fixture)
        assert response.status_code==201
        access=response.json()["access"]
        response=client.put("/api/profile/",headers={"Authorization":"Bearer "+access},json={
            "name":label+" Stabilization Patient","age":30,"gender":"Male","height_cm":"170","weight_kg":"65",
            "dietary_preference":"vegetarian","goal":"general wellness","activity_level":"moderate","pregnancy_information":"not_applicable"})
        assert response.status_code==200
        fixtures.append(fixture)
    report={"new_synthetic_accounts":2,"existing_patient_records_modified":False,"assessment_started":False,"checks":{}}
    start=time.monotonic()
    adb("shell","am","start","-n",PACKAGE+"/com.example.vedaahar.MainActivity")
    login(fixtures[0]); complete()
    report["checks"]["fresh_ui_completion"]=True
    adb("shell","am","force-stop",PACKAGE)
    adb("shell","am","start","-n",PACKAGE+"/com.example.vedaahar.MainActivity")
    wait_for("Your health journey starts here")
    report["checks"]["force_stop_restore"]=True
    logout(); login(fixtures[0]); wait_for("Your health journey starts here")
    report["checks"]["same_account_relogin_skips_onboarding"]=True
    logout(); login(fixtures[1]); wait_for("Your data. Your health. Our priority.")
    report["checks"]["second_account_does_not_inherit_completion"]=True
    complete()
    report["checks"]["second_account_ui_completion"]=True
    logout(); login(fixtures[0]); wait_for("Your health journey starts here")
    report["checks"]["first_account_restored_after_switch"]=True
    assert "First" in text_nodes() and "Second" not in text_nodes()
    report["checks"]["patient_name_isolated"]=True
    report["seconds"]=round(time.monotonic()-start,3)
    (ROOT/"output/voice-phase7/onboarding-live.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report))
    adb("shell","am","start","-n","com.vedamrit/com.example.vedaahar.MainActivity")


if __name__ == "__main__": main()
