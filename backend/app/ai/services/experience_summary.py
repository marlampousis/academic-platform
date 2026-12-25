"""Summarize declared records without inferring employment or eligibility."""
from datetime import date

from app.teaching_experience.schemas import normalize_academic_year


def summarize_experience(candidate, as_of: date | None):
    years = {}
    teaching_review = []
    for course in sorted(candidate.teaching_experience, key=lambda row: row.id):
        try:
            year = normalize_academic_year(course.academic_year)
        except ValueError:
            year = None
        # The label alone cannot establish the date a semester started or ended.
        if not year or not as_of or int(year[:4]) > as_of.year or year.startswith("0000"):
            teaching_review.append(course.id)
            continue
        years.setdefault(year, []).append(course.id)

    intervals = []
    project_review = []
    clipped = []
    for project in sorted(candidate.research_projects, key=lambda row: row.id):
        start, end = project.start_date, project.end_date
        if not as_of or not start or not end or start > end or start > as_of:
            project_review.append(project.id)
            continue
        if end > as_of:
            clipped.append(project.id)
        intervals.append((start, min(end, as_of), project.id))

    spans = []
    for start, end, record_id in sorted(intervals):
        if spans and start <= spans[-1]["end"]:
            spans[-1]["end"] = max(spans[-1]["end"], end)
            spans[-1]["record_ids"].append(record_id)
        else:
            spans.append({"start": start, "end": end, "record_ids": [record_id]})

    days = sum((span["end"] - span["start"]).days + 1 for span in spans)
    return {
        "as_of": as_of.isoformat() if as_of else None,
        "distinct_academic_years": len(years) if years else None,
        "teaching_ids_by_year": dict(sorted(years.items())),
        "teaching_ids_for_review": teaching_review,
        "project_calendar_days": days if spans else None,
        "project_spans": [
            {"start": span["start"].isoformat(), "end": span["end"].isoformat(),
             "record_ids": span["record_ids"]} for span in spans
        ],
        "project_ids_clipped_to_submission": clipped,
        "project_ids_for_review": project_review,
    }
