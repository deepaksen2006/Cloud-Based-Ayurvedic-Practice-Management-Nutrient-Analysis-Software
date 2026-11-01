"""Compare a synthetic device checkpoint with the actual Kotlin scorers, offline.

Input: {bank_version, answers: {component: {id: option}}, device_results: {...}}.
No Android writes, networking, models, questionnaire copy or Python score formula.
Requires the project's existing Java and cached Kotlin/Gson artifacts.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def audit(payload, self_check=False):
    manifest = json.loads((ROOT / "backend/apps/voice_gateway/data/manifest.json").read_text(encoding="utf-8"))
    assert payload["bank_version"] == manifest["bank_version"], "Checkpoint bank differs from current manifest"
    sources = manifest["sources"]
    for name, expected in sources.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, "Canonical engine source changed"
    assert payload["answers"] and set(payload["answers"]) == set(payload["device_results"])
    assert set(payload["answers"]) <= {"prakriti", "vikriti", "agni"}
    version = re.search(r'^kotlin = "([^"]+)"', (ROOT / "gradle/libs.versions.toml").read_text(), re.M).group(1)
    cache = Path(os.environ.get("GRADLE_USER_HOME", Path.home() / ".gradle")) / "caches/modules-2/files-2.1"

    def jar(group, artifact, number):
        found = list((cache / group / artifact / number).glob(f"*/{artifact}-{number}.jar"))
        if len(found) != 1:
            raise RuntimeError(f"Missing/ambiguous cached {artifact}:{number}; no download attempted")
        return str(found[0])

    stdlib = jar("org.jetbrains.kotlin", "kotlin-stdlib", version)
    annotations = jar("org.jetbrains", "annotations", "13.0")
    gson = jar("com.google.code.gson", "gson", "2.11.0")
    compiler = [jar("org.jetbrains.kotlin", name, version) for name in
                ("kotlin-compiler-embeddable", "kotlin-daemon-embeddable", "kotlin-script-runtime")]
    compiler += [stdlib, annotations, jar("org.jetbrains.kotlin", "kotlin-reflect", "1.6.10"),
                 jar("org.jetbrains.kotlinx", "kotlinx-coroutines-core-jvm", "1.8.0")]
    java = shutil.which("java")
    if not java:
        raise RuntimeError("Existing Java runtime required; nothing installed")
    build = (ROOT / "build").resolve()
    build.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="voice-score-parity-", dir=build) as tmp:
        assert Path(tmp).resolve().is_relative_to(build)
        compiled = subprocess.run([java, "-Dfile.encoding=UTF-8", "-cp", os.pathsep.join(compiler),
            "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-no-stdlib", "-no-reflect", "-classpath",
            os.pathsep.join([stdlib, annotations, gson]), "-d", tmp,
            *(str(ROOT / name) for name in sources), str(ROOT / "scripts/NativeVoiceScoreParity.kt")],
            capture_output=True, timeout=60)
        if compiled.returncode:
            raise RuntimeError("Offline Kotlin compilation failed: " + compiled.stderr.decode("utf-8", errors="replace")[:1500])

        def run(value):
            return subprocess.run([java, "-Dfile.encoding=UTF-8", "-cp", os.pathsep.join([tmp, stdlib, gson]),
                "NativeVoiceScoreParityKt"], input=json.dumps(value).encode(), capture_output=True, timeout=15)

        actual = run(payload)
        if actual.returncode:
            raise RuntimeError("Native scorer rejected checkpoint choices; no result claimed")
        results = json.loads(actual.stdout)
        matches = {component: results.get(component) == expected
                   for component, expected in payload["device_results"].items()}
        assert set(results) == set(matches), "Unexpected native result components"
        controls = {}
        if self_check:
            altered = copy.deepcopy(payload)
            component = next(iter(altered["answers"]))
            native = next(c for c in manifest["components"] if c["id"] == component)
            question = native["questions"][0]
            old = altered["answers"][component][question["id"]]
            altered["answers"][component][question["id"]] = next(o["id"] for o in question["options"] if o["id"] != old)
            changed = run(altered)
            controls["changed_choice_detected_against_original_result"] = (
                changed.returncode == 0 and json.loads(changed.stdout) != payload["device_results"])
            invalid = copy.deepcopy(payload)
            invalid["answers"][component][question["id"]] = "__invalid_option__"
            controls["invalid_option_rejected_by_native_engine"] = run(invalid).returncode != 0
    return {"status": "PASS" if all(matches.values()) and all(controls.values()) else "FAIL",
            "bank_version": manifest["bank_version"], "kotlin_version": version, "cached_gson_version": "2.11.0",
            "components": list(matches), "native_result_matches_device": matches, "native_results": results,
            "engine_source_sha256": sources, "negative_controls": controls,
            "completion_time_metadata": "Supplied unchanged to existing optional Kotlin engine parameters; not an independent clock check",
            "physical_speech_test": False, "app_or_database_writes": False, "packages_or_models_downloaded": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--self-check", action="store_true")
    args = parser.parse_args()
    report = audit(json.loads(args.input.read_text(encoding="utf-8")), args.self_check)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("status", "components", "native_result_matches_device", "negative_controls")}))
    if report["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
