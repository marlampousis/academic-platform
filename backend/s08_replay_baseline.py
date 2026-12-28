"""Recompute S08 pilot metrics locally without a provider or database."""
import argparse
import json
from zipfile import ZipFile

from s08_cv_compare import compare
from s08_cv_pilot import AcademicCVExtraction, read_kit


def replay(kit, results):
    texts, targets = read_kit(kit)
    scores = {}
    with ZipFile(results) as archive:
        for case, source in texts.items():
            name = case + ".json"
            if archive.namelist().count(name) != 1 or archive.getinfo(name).file_size > 1000000:
                raise ValueError(f"{case}: missing, duplicate or oversized result")
            run = json.loads(archive.read(name))
            if run["case"] != case or run["model"] != "gemini-3.5-flash-lite":
                raise ValueError(f"{case}: incorrect case or model")
            output = AcademicCVExtraction.model_validate(run["extraction"]).model_dump(mode="json")
            score = compare(case, source, targets[case]["expected"], output)
            if score != run["comparison"]:
                raise ValueError(f"{case}: comparison changed. Review before using the baseline.")
            scores[case] = score
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit")
    parser.add_argument("results")
    args = parser.parse_args()
    scores = replay(args.kit, args.results)
    for lang in ("EN", "EL", "all"):
        rows = [s for k, s in scores.items() if lang == "all" or k.endswith("_" + lang)]
        matched = sum(s["matched_fields"] for s in rows)
        fields = sum(s["reference_fields"] for s in rows)
        paired = sum(s["paired"] for s in rows)
        excerpts = sum(s["paired_with_exact_excerpt"] for s in rows)
        print(f"{lang} | fields {matched}/{fields} | paired {paired} | exact excerpts {excerpts}")
    print("Baseline replay passed. No provider calls or database changes.")
