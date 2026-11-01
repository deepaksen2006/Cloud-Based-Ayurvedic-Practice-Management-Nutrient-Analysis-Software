"""Explicit public-question-only TTS diagnostics; audio/text payloads stay in RAM."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "vedamrit-voice-assistant"))
from voice_service.tts.windows_english import WindowsEnglishTTS
from voice_service.audio.wav import decode_wav


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--before", action="store_true")
    args = parser.parse_args()
    manifest = json.loads((ROOT/"backend/apps/voice_gateway/data/manifest.json").read_text(encoding="utf-8"))
    questions = [q for c in manifest["components"] for q in c["questions"]]
    spoken = lambda q: q["prompt"] + "\n" + "\n".join("Option {}. {}".format(i, o["label"]) for i,o in enumerate(q["options"],1))
    first = spoken(questions[0])
    longest = max(map(spoken, questions), key=len)
    results = []
    diagnostics = []
    def runner(command, **kwargs):
        start = time.monotonic()
        row = {"executable":Path(command[0]).name, "shell":kwargs.get("shell", False),
               "encoded_command":"-EncodedCommand" in command, "timeout":kwargs.get("timeout")}
        try:
            proc = subprocess.run(command, **kwargs)
            row.update(returncode=proc.returncode, stdout_bytes=len(proc.stdout), stderr_bytes=len(proc.stderr))
            return proc
        except OSError as exc:
            row.update(os_error=type(exc).__name__, winerror=getattr(exc,"winerror",None))
            raise
        finally:
            row["seconds"] = round(time.monotonic()-start,4)
            diagnostics.append(row)
    adapter = WindowsEnglishTTS(timeout=15, runner=runner)
    fixtures = [("short_question",questions[0]["prompt"]), ("actual_question_and_options", first)]
    if not args.before:
        fixtures += [("longest_native_question_and_options", longest), ("repeated_actual_question", first)]
    for label, text in fixtures:
        start = time.monotonic()
        row = {"fixture":label, "characters":len(text), "text_sha256":hashlib.sha256(text.encode()).hexdigest()}
        try:
            raw = adapter.synthesize_wav(text)
            clip = decode_wav(raw)
            row.update(success=True, wav_bytes=len(raw), sample_rate=clip.sample_rate, duration_seconds=len(clip.samples)/clip.sample_rate)
            del raw, clip
        except Exception as exc:
            row.update(success=False, error=type(exc).__name__)
        row["seconds"] = round(time.monotonic()-start,4)
        results.append(row)
    report = {"before_fix":args.before, "public_questions_only":True, "audio_saved":False,
              "results":results, "subprocess_diagnostics":diagnostics}
    Path(args.output).write_text(json.dumps(report,indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
