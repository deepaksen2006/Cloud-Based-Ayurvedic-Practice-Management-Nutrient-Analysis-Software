"""Export actual Kotlin question objects using cached compiler artifacts, offline.

Run `python -B scripts/export_voice_manifest.py [--check]` from this repository.
No Gradle resolution, Android edits, package installation or model imports.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [f"app/src/main/java/com/example/vedaahar/{part}/{name}AssessmentEngine.kt" for part, name in (
    ("prakriti", "Prakriti"), ("vikriti", "Vikriti"), ("agni", "Agni"))]
TARGET = ROOT / "backend/apps/voice_gateway/data/manifest.json"


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf8")


def generate():
    version = re.search(r'^kotlin = "([^"]+)"', (ROOT / "gradle/libs.versions.toml").read_text(), re.M).group(1)
    cache = Path(os.environ.get("GRADLE_USER_HOME", Path.home() / ".gradle")) / "caches/modules-2/files-2.1"
    def jar(group, artifact, version):
        found = list((cache / group / artifact / version).glob(f"*/{artifact}-{version}.jar"))
        if len(found) != 1:
            raise RuntimeError(f"Missing/ambiguous cached {artifact}:{version}; no download attempted.")
        return str(found[0])
    stdlib = jar("org.jetbrains.kotlin", "kotlin-stdlib", version)
    annotations = jar("org.jetbrains", "annotations", "13.0")
    compiler = [jar("org.jetbrains.kotlin", a, version) for a in ("kotlin-compiler-embeddable", "kotlin-daemon-embeddable", "kotlin-script-runtime")]
    compiler += [stdlib, annotations, jar("org.jetbrains.kotlin", "kotlin-reflect", "1.6.10"),
                 jar("org.jetbrains.kotlinx", "kotlinx-coroutines-core-jvm", "1.8.0")]
    java = shutil.which("java")
    if not java:
        raise RuntimeError("Existing Java runtime required; nothing installed.")
    with tempfile.TemporaryDirectory(prefix="vedamrit-voice-export-") as tmp:
        subprocess.run([java, "-Dfile.encoding=UTF-8", "-cp", os.pathsep.join(compiler), "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler",
                        "-no-stdlib", "-no-reflect", "-classpath", os.pathsep.join([stdlib, annotations]), "-d", tmp,
                        *(str(ROOT / source) for source in SOURCES), str(ROOT / "scripts/ExportVoiceManifest.kt")],
                       check=True, capture_output=True, timeout=60)
        output = subprocess.run([java, "-Dfile.encoding=UTF-8", "-cp", os.pathsep.join([tmp, stdlib]), "ExportVoiceManifestKt"],
                                check=True, capture_output=True, timeout=15).stdout
    content = {"schema_version": 1, "presentation_locale": "en", "components": json.loads(output),
               "sources": {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in SOURCES}}
    content["bank_version"] = hashlib.sha256(canonical(content)).hexdigest()
    return content


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    content = generate()
    data = json.dumps(content, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if TARGET.read_text(encoding="utf8") != data:
            raise SystemExit("Generated manifest is stale; regenerate/review before deployment.")
    else:
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        TARGET.write_text(data, encoding="utf8")
    print(json.dumps({"checked": args.check, "bank_version": content["bank_version"],
                      "question_counts": {c["id"]: len(c["questions"]) for c in content["components"]}}))


if __name__ == "__main__":
    main()
