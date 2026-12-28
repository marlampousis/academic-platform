"""Reproduce the baseline offline, optionally run the 12 synthetic cases on Gemini."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from zipfile import ZipFile, ZIP_DEFLATED

from s08_cv_pilot import HASHES, read_kit
from s08_cv_compare import compare
from s08_replay_baseline import replay

MODEL = "gemini-3.5-flash-lite"
OUT = Path.home() / "AcademicPlatform_S08" / "phase_c_v1"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summary(scores, name):
    for lang in ("EN", "EL", "all"):
        rows = [s for k, s in scores.items() if lang == "all" or k.endswith("_" + lang)]
        def total(key):
            return sum(row[key] for row in rows)
        print(name, lang, "| fields", total("matched_fields"), "/", total("reference_fields"),
              "| paired", total("paired"), "| exact excerpts", total("paired_with_exact_excerpt"),
              "| extracted", total("extracted"))


def write_json(path, data):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


def collect(folder, manifest, sources, targets, factory):
    folder.mkdir(parents=True, exist_ok=True)
    metadata = folder / "manifest.json"
    if not metadata.exists():
        write_json(metadata, manifest)
    if json.loads(metadata.read_text(encoding="utf-8")) != manifest:
        raise SystemExit("Run inputs changed. Keep this folder and inspect before continuing.")
    service = None
    scores = {}
    for case, source in sources.items():
        path = folder / (case + ".json")
        expected = targets[case]["expected"]
        if path.exists():
            run = json.loads(path.read_text(encoding="utf-8"))
            if (run["case"] != case or run["model"] != MODEL or run["manifest"] != manifest
                    or run["comparison"] != compare(case, source, expected, run["extraction"])):
                raise SystemExit(f"Saved result mismatch for {case}")
            print(case, "already saved")
        else:
            if service is None:
                service = factory()
            print(case, "sending synthetic CV", flush=True)
            started = time.monotonic()
            try:
                output = service.extract(cv_text=source, source_id=case).model_dump(mode="json")
            except Exception as exc:
                with (folder / "failures.log").open("a", encoding="utf-8") as log:
                    print(datetime.now(timezone.utc).isoformat(), case, type(exc).__name__, file=log)
                raise SystemExit(f"{case} failed ({type(exc).__name__}). Rerun to resume.") from None
            run = dict(case=case, model=MODEL, manifest=manifest, extraction=output,
                       completed=datetime.now(timezone.utc).isoformat(),
                       elapsed_seconds=round(time.monotonic() - started, 3),
                       comparison=compare(case, source, expected, output))
            write_json(path, run)
        scores[case] = run["comparison"]
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("--live", action="store_true", help="Send synthetic PDF text to Gemini")
    args = parser.parse_args()
    sources, targets = read_kit(args.kit)
    baseline = replay(args.kit, args.baseline)
    if len(sources) != 12 or set(sources) != {p[:-4] for p in HASHES}:
        raise SystemExit("Expected the original twelve synthetic cases")
    summary(baseline, "Baseline")
    if not args.live:
        print("Offline checks passed. No provider calls or writes.")
        return
    root = Path(__file__).resolve().parent
    if Path.cwd() != root:
        raise SystemExit("Run from backend")
    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()
    if git("status", "--porcelain", "--untracked-files=no", "--", "."):
        raise SystemExit("Commit or set aside backend changes before the experiment.")
    manifest = dict(commit=git("rev-parse", "HEAD"), kit=digest(args.kit),
                    baseline=digest(args.baseline), model=MODEL)
    os.environ.update(EMAIL_ENABLED="false", GEMINI_MODEL=MODEL)
    def factory():
        from app.ai.services.extraction_service import create_gemini_extraction_service
        return create_gemini_extraction_service()
    print("Output folder", OUT)
    scores = collect(OUT, manifest, sources, targets, factory)
    summary(scores, "Phase C")
    archive = OUT / "S08_Phase_C_v1.zip"
    if not archive.exists():
        with ZipFile(archive, "x", ZIP_DEFLATED) as z:
            for name in ["manifest.json", *(case + ".json" for case in sources), "failures.log"]:
                if (OUT / name).exists():
                    z.write(OUT / name, name)
    if replay(args.kit, archive) != scores:
        raise SystemExit("Archive replay differs from saved results")
    print("Verified archive", archive)


if __name__ == "__main__":
    main()
