"""Conservative checks for the fixed bilingual pilot. No semantic grading."""
from decimal import Decimal
import unicodedata


def norm(value):
    if isinstance(value, str):
        return " ".join(unicodedata.normalize("NFC", value).casefold().split())
    return value


def compare(case, source, expected, actual):
    matched = total = paired = exact = 0
    notes = []

    def fields(label, reference, record):
        nonlocal matched, total
        for key, value in reference.items():
            total += 1
            if record is None:
                continue
            got = record.get(key)
            if key == "funding_amount" and got is not None and value is not None:
                same = Decimal(str(got)) == Decimal(str(value))
            else:
                same = norm(got) == norm(value)
            if same:
                matched += 1
            else:
                notes.append(f"{label}.{key} expected {value!r}, received {got!r}")

    fields("profile", {"specialization": expected["specialization"]}, actual)
    count = 0
    for group in ("degrees", "publications", "teaching_experience", "research_projects"):
        key = {"degrees": "degree_type", "teaching_experience": "course_title"}.get(group, "title")
        remaining = list(actual[group])
        count += len(remaining)
        for ref in expected[group]:
            label = f"{group} / {ref[key]}"
            candidates = [r for r in remaining if norm(r[key]) == norm(ref[key])]
            if len(candidates) != 1:
                notes.append(f"{label} needs review ({len(candidates)} matching records)")
                fields(label, ref, None)
                continue
            row = candidates[0]
            remaining.remove(row)
            paired += 1
            fields(label, ref, row)
            if any(e["source_id"] == case and e["excerpt"].strip() and e["excerpt"] in source
                   for e in row.get("evidence", [])):
                exact += 1
            else:
                notes.append(f"{label} needs an exact source excerpt")
        for row in remaining:
            notes.append(f"Unpaired {group} / {row[key]}")
    # Review-only diagnostics for these fixed synthetic fixtures.
    footers = ("Fictional academic record for software testing only",
               "Φανταστικό βιογραφικό αποκλειστικά για δοκιμές λογισμικού")
    for field in ("biography", "research_areas", "specialization"):
        if any(norm(footer) in norm(actual.get(field) or "") for footer in footers):
            notes.append(f"{field} contains a synthetic CV disclaimer")
    if case in ("R03_EN", "R03_EL"):
        for project in actual["research_projects"]:
            if project.get("currency") is not None:
                notes.append("R03 provides no funding currency. Review currency.")
            if norm(project.get("funding_organization") or "") != "bay research fund":
                notes.append("R03: check the named funder against Bay Research Fund.")
    if case in ("R04_EN", "R04_EL"):
        notes.append("R04: only the MSc is awarded. Doctoral candidacy began in 2024. "
                     "Inspect the excerpts and issues for an in-progress qualification.")
        for degree in actual["degrees"]:
            if norm(degree.get("degree_type")) == "msc":
                continue
            notes.append(f"R04: review non-MSc record {degree.get('title')!r}. "
                         "The CV supplies no doctoral institution or award.")
            if degree.get("end_year") is not None:
                notes.append("R04: no doctoral end year is supplied. Check the extra record.")
    if case in ("R05_EN", "R05_EL") and len(actual["publications"]) != 1:
        notes.append("R05: two citations describe one work. Review publication count.")
    if case in ("R06_EN", "R06_EL"):
        for record in actual["publications"]:
            if record.get("publication_year") is not None:
                notes.append("R06: publication year is absent from the source.")
        for record in actual["teaching_experience"]:
            if record.get("hours_per_week") is not None:
                notes.append("R06: weekly hours are absent from the source.")
        if actual["research_projects"]:
            notes.append("R06: no research project is listed.")
    for area in (actual.get("research_areas") or "").split(","):
        if area.strip() and norm(area) not in norm(source):
            notes.append(f"Check research area against source: {area.strip()}")
    return {"paired": paired, "expected": sum(len(expected[k]) for k in
            ("degrees", "publications", "teaching_experience", "research_projects")),
            "extracted": count, "matched_fields": matched, "reference_fields": total,
            "paired_with_exact_excerpt": exact, "review": notes}


def teaching_summary(records):
    """Diagnostic only. Preserve the baseline field score and flag uncertain dates."""
    import re

    years = set()
    unresolved = 0
    for row in records:
        match = re.fullmatch(r"([0-9]{4})\s*[-–—/]\s*([0-9]{4})",
                             (row.get("academic_year") or "").strip())
        if not match or int(match[2]) != int(match[1]) + 1:
            unresolved += 1
            continue
        years.add(f"{match[1]}-{match[2]}")
    return {"records": len(records), "years": sorted(years),
            "distinct_years": len(years), "unresolved": unresolved}
