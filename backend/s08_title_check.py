"""Offline title-only diagnostic on archived outputs. No model or database."""
import argparse
import json
from zipfile import ZipFile

from app.ai.services.degree_titles import restore_titles
from app.ai.services.evidence_validation import validate_extraction_evidence
from s08_replay_baseline import replay
from s08_cv_pilot import AcademicCVExtraction, read_kit
from s08_cv_compare import compare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit")
    parser.add_argument("results")
    args = parser.parse_args()
    baseline = replay(args.kit, args.results)
    sources, targets = read_kit(args.kit)
    with ZipFile(args.results) as archive:
        for case, source in sources.items():
            raw = json.loads(archive.read(case + ".json"))["extraction"]
            cv = AcademicCVExtraction.model_validate(raw)
            validate_extraction_evidence(cv, cv_text=source, source_id=case)
            revised = restore_titles(cv)
            changed = sum(a.title != b.title for a, b in zip(cv.degrees, revised.degrees))
            score = compare(case, source, targets[case]["expected"], revised.model_dump(mode="json"))
            print(case, "| titles restored", changed, "| fields", baseline[case]["matched_fields"],
                  "->", score["matched_fields"], "/", score["reference_fields"])
    print("Archived output diagnostic only. No live extraction, database writes or archive changes.")


if __name__ == "__main__":
    main()
