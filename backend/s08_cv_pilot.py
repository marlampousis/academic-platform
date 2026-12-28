"""Read-only S08 pilot. Only --live sends a single synthetic CV to Gemini."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import zipfile

from app.ai.services.document_extraction_service import extract_document_text
from app.ai.schemas.extraction import AcademicCVExtraction

ROOT = Path(__file__).resolve().parent
HASHES = json.loads((ROOT / "s08_pilot_hashes.json").read_text())
GROUPS = ("degrees", "publications", "teaching_experience", "research_projects")


def read_kit(path):
    texts = {}
    with zipfile.ZipFile(path) as kit:
        for name in [*HASHES, "reference.json"]:
            if kit.namelist().count(name) != 1 or kit.getinfo(name).file_size > 1000000:
                raise ValueError(f"Check kit entry {name}")
            raw = kit.read(name)
            if name == "reference.json":
                reference = json.loads(raw)
                continue
            if hashlib.sha256(raw).hexdigest() != HASHES[name]:
                raise ValueError(f"Unexpected PDF hash for {name}")
            texts[name[:-4]] = extract_document_text(filename=name, content=raw)
    if set(reference) != set(texts):
        raise ValueError("Reference case IDs differ")
    for case, source in texts.items():
        expected = reference[case]["expected"]
        AcademicCVExtraction.model_validate(expected)
        for group in GROUPS:
            for record in expected[group]:
                if any(str(v) not in source for v in record.values() if v is not None):
                    raise ValueError(f"{case} missing source text in {group}")
    return texts, reference


def run_live(case, source, expected):
    from app.ai.services.extraction_service import create_gemini_extraction_service
    service = create_gemini_extraction_service()
    print(case, "Gemini", os.getenv("GEMINI_MODEL"), datetime.now(timezone.utc).isoformat())
    result = service.extract(cv_text=source, source_id=case)
    print(result.model_dump_json(indent=2))
    print("Record counts | expected | extracted")
    for group in GROUPS:
        print(group, len(expected[group]), len(getattr(result, group)))
    from s08_cv_compare import compare, teaching_summary
    print(json.dumps(compare(case, source, expected, result.model_dump(mode="json")),
                     indent=2, ensure_ascii=False))
    print("Teaching | expected", teaching_summary(expected["teaching_experience"]))
    print("Teaching | extracted", teaching_summary(result.model_dump(mode="json")["teaching_experience"]))
    print("Review translations, inferred fields and excerpt relevance manually. No records saved.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--live", choices=sorted(n[:-4] for n in HASHES))
    args = parser.parse_args()
    try:
        texts, targets = read_kit(args.archive)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
        raise SystemExit(f"STOP - kit check failed ({type(exc).__name__})") from None
    print(f"{len(texts)} synthetic CVs passed PDF and reference text checks")
    if not args.live:
        print("Offline only. No AI calls or database changes.")
        return
    try:
        run_live(args.live, texts[args.live], targets[args.live]["expected"])
    except Exception as exc:
        cause = exc.__cause__ or exc
        raise SystemExit(f"STOP - {type(exc).__name__} / {type(cause).__name__}. "
                         "Check local Gemini configuration and provider availability.") from None


if __name__ == "__main__":
    main()
