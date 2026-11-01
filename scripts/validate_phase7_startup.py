"""Read-only actual main-app force-stop/start checks; never answers a question."""
import json
from pathlib import Path
import time
from drive_voice_phase6 import adb, tree

ROOT=Path(__file__).resolve().parents[1]


def main():
    rows=[]
    for index in range(3):
        adb("shell","am","force-stop","com.vedamrit")
        start=time.monotonic()
        adb("shell","am","start","-n","com.vedamrit/com.example.vedaahar.MainActivity")
        for attempt in range(10):
            texts={n.attrib.get("text","") for n in tree().iter("node")}
            consent="Your data. Your health. Our priority." in texts
            profile="Complete Your Patient Profile" in texts
            home="Your health journey starts here" in texts
            if home or consent or profile:
                break
        row={"restart":index+1,"home":home,"consent":consent,"profile":profile,"seconds":round(time.monotonic()-start,3)}
        rows.append(row)
        assert home and not consent and not profile, "Completed onboarding unexpectedly displayed"
    (ROOT/"output/voice-phase7/startup-live.json").write_text(json.dumps(rows,indent=2),encoding="utf-8")
    print(json.dumps(rows))


if __name__ == "__main__": main()
