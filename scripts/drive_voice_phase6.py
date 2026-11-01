"""Explicit ADB UI actions for the authorized main-app Phase 6 test session.

UI XML stays in RAM (/dev/tty), not a phone file. Patient test credentials are
read from the disposable harness only, never printed. No raw audio is collected.
"""
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ADB = Path(r"C:\Users\Care\AppData\Local\Android\Sdk\platform-tools\adb.exe")
SERIAL = "6dea27cd"


def adb(*args):
    result = subprocess.run([str(ADB), "-s", SERIAL, *args], capture_output=True, timeout=20)
    if result.returncode:
        raise RuntimeError("ADB action failed")
    return result.stdout.decode("utf-8", errors="replace")


def tree():
    raw = adb("exec-out", "uiautomator", "dump", "/dev/tty")
    return ET.fromstring(raw[raw.index("<?xml"):raw.index("</hierarchy>") + len("</hierarchy>")])


def tap_node(node):
    bounds = [int(x) for x in re.findall(r"\d+", node.attrib["bounds"])]
    adb("shell", "input", "tap", str((bounds[0] + bounds[2])//2), str((bounds[1] + bounds[3])//2))


def tap(label):
    nodes = [n for n in tree().iter("node") if label in
             tuple(re.sub(r"\s+", " ", n.attrib.get(field, "")) for field in ("text", "content-desc"))]
    if not nodes:
        raise RuntimeError("Requested control is not currently visible: " + label)
    tap_node(nodes[-1])


def inspect():
    nodes = list(tree().iter("node"))
    # Never print editable fields, passwords, email addresses or a spoken transcript.
    texts = []
    skip_transcript = False
    for n in nodes:
        value = n.attrib.get("text") or n.attrib.get("content-desc")
        if value == "Recognized transcript":
            skip_transcript = True
            continue
        if skip_transcript and value:
            skip_transcript = False
            texts.append({"text":"[transcript omitted]"})
            continue
        if not value or n.attrib.get("password") == "true" or "EditText" in n.attrib.get("class", ""):
            continue
        if "@" in value or value.lower().startswith(("heard:", "transcript:", "recognized transcript")):
            continue
        texts.append({"text": value, "bounds": n.attrib["bounds"], "enabled": n.attrib.get("enabled")})
    print(json.dumps(texts, ensure_ascii=True))


def open_control(label):
    for attempt in range(7):
        try:
            tap(label)
            return
        except RuntimeError:
            if attempt == 6:
                raise
            adb("shell", "input", "swipe", "530", "1900", "530", "650", "350")


def login(other=False):
    run = Path((ROOT/"build/voice-phase6-current/path.txt").read_text(encoding="utf-8"))
    credentials = json.loads((run/"device-login.json").read_text(encoding="utf-8"))
    fields = [n for n in tree().iter("node") if "EditText" in n.attrib.get("class", "")]
    assert len(fields) == 2, "Open the normal patient login form first"
    for node, value in zip(fields, (credentials["other_identifier" if other else "identifier"], credentials["password"])):
        tap_node(node)
        adb("shell", "input", "keycombination", "113", "29")  # Ctrl+A; replace an existing test value.
        adb("shell", "input", "text", shlex.quote(value))
    adb("shell", "input", "keyevent", "4")  # Keyboard only; credentials remain in UI.
    tap("Login")
    print("Submitted dedicated synthetic patient credentials through the normal login UI.")


def prepare_profiles():
    # Normal JWT-protected profile API, confined to this fresh disposable DB.
    import urllib.request
    run = Path((ROOT/"build/voice-phase6-current/path.txt").read_text(encoding="utf-8"))
    report = json.loads((run/"report.json").read_text(encoding="utf-8"))
    assert report["live_database_used"] is False and report["postgres_port"] != 5432
    credentials = json.loads((run/"device-login.json").read_text(encoding="utf-8"))
    for field in ("identifier", "other_identifier"):
        assert credentials[field].startswith("phase6-") and credentials[field].endswith("@example.invalid")
        request = urllib.request.Request("http://127.0.0.1:8000/api/auth/login/", method="POST",
            data=json.dumps({"identifier":credentials[field], "password":credentials["password"]}).encode(),
            headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(request, timeout=10) as response:
            access = json.load(response)["access"]
        profile = {"name":"Voice Test Patient" if field == "identifier" else "Other Test Patient", "age":30,
            "gender":"Male", "height_cm":"170", "weight_kg":"65", "dietary_preference":"vegetarian",
            "goal":"general wellness", "activity_level":"moderate", "pregnancy_information":"not_applicable"}
        request = urllib.request.Request("http://127.0.0.1:8000/api/profile/", method="PUT", data=json.dumps(profile).encode(),
            headers={"Content-Type":"application/json", "Authorization":"Bearer "+access})
        with urllib.request.urlopen(request, timeout=10) as response:
            assert response.status == 200
    print("Prepared synthetic profiles through the existing authenticated profile API.")


def observe_turn(expected="I choose option two"):
    # A live transcript is inspected in RAM only. Emit comparison/results, not
    # speech text or a screenshot/XML file. Current prompts/options are public.
    root = tree()
    nodes = list(root.iter("node"))
    parents = {child:parent for parent in root.iter() for child in parent}
    def control_enabled(node):
        clickable = False
        while node is not None:
            if node.attrib.get("enabled") == "false":
                return False
            clickable = clickable or node.attrib.get("clickable") == "true"
            node = parents.get(node)
        return clickable
    texts = [n.attrib.get("text", "") for n in nodes if n.attrib.get("text")]
    transcript = ""
    if "Recognized transcript" in texts:
        index = texts.index("Recognized transcript")
        if index + 1 < len(texts):
            transcript = texts[index+1]
    clean = lambda value: re.sub(r"[^\w\u0900-\u097f]+", " ", value.casefold()).strip().rstrip("।॥ ")
    result = {"transcript_present":bool(transcript), "transcript_characters":len(transcript),
              "expected_phrase_match":clean(transcript) == clean(expected),
              "proposed_answer":[t for t in texts if t.startswith("Confirm this answer:")],
              "progress":[t for t in texts if "of 53 answers confirmed" in t],
              "errors":[t for t in texts if "unavailable" in t.lower() or "could not" in t.lower()],
              "confirm_visible_enabled":any(n.attrib.get("text") == "Confirm answer" and control_enabled(n) for n in nodes)}
    print(json.dumps(result, ensure_ascii=True))


def audit_device():
    # Read ONLY the known disposable patient's partition, never enumerate/read
    # the owner's other preferences or authentication tokens.
    import hashlib
    import urllib.request
    run = Path((ROOT/"build/voice-phase6-current/path.txt").read_text(encoding="utf-8"))
    report = json.loads((run/"report.json").read_text(encoding="utf-8"))
    assert not report["live_database_used"] and report["postgres_port"] != 5432
    credentials = json.loads((run/"device-login.json").read_text(encoding="utf-8"))
    result = {}
    for label, field in (("test_patient", "identifier"), ("other_test_patient", "other_identifier")):
        assert credentials[field].startswith("phase6-") and credentials[field].endswith("@example.invalid")
        request = urllib.request.Request("http://127.0.0.1:8000/api/auth/login/", method="POST",
            data=json.dumps({"identifier":credentials[field], "password":credentials["password"]}).encode(),
            headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(request, timeout=10) as response:
            user_id = json.load(response)["user"]["id"]
        owner = "http://127.0.0.1:8000|" + str(user_id)
        suffix = hashlib.sha256(owner.encode()).hexdigest()
        path = "shared_prefs/vedaahar_assessment_drafts_patient_" + suffix + ".xml"
        read = subprocess.run([str(ADB), "-s", SERIAL, "exec-out", "run-as", "com.vedamrit", "cat", path],
                              capture_output=True, timeout=10)
        if read.returncode and b"No such file" not in read.stderr + read.stdout:
            raise RuntimeError("Could not inspect the synthetic patient's draft partition")
        raw = read.stdout.decode("utf-8") if b"No such file" not in read.stderr + read.stdout else ""
        answers = {}
        if raw.strip():
            if not raw.lstrip().startswith("<?xml"):
                raise RuntimeError("Synthetic draft inspection returned a non-XML diagnostic: " + raw[:160])
            for node in ET.fromstring(raw).findall("string"):
                if node.attrib.get("name") in ("prakriti", "vikriti", "agni"):
                    answers[node.attrib["name"]] = json.loads(node.text)
        result[label] = {"confirmed_drafts":answers, "draft_count":sum(map(len, answers.values()))}
    print(json.dumps(result))


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "inspect":
        inspect()
    elif action == "tap":
        tap(sys.argv[2])
    elif action == "scroll":
        direction = sys.argv[2] if len(sys.argv) > 2 else "down"
        adb("shell", "input", "swipe", "530", "1900" if direction == "down" else "650",
            "530", "650" if direction == "down" else "1900", "350")
    elif action == "back":
        adb("shell", "input", "keyevent", "4")
    elif action == "login":
        login(len(sys.argv) > 2 and sys.argv[2] == "other")
    elif action == "prepare-profiles":
        prepare_profiles()
    elif action == "open":
        open_control(sys.argv[2])
    elif action == "observe-turn":
        observe_turn(sys.argv[2] if len(sys.argv) > 2 else "I choose option two")
    elif action == "audit-device":
        audit_device()
    elif action == "package":
        print(sorted({n.attrib.get("package", "") for n in tree().iter("node")}))
    else:
        raise ValueError("Unsupported explicit action")
