"""Conservative status checks on exact excerpts before candidate review."""
import re
import unicodedata

from app.ai.schemas.extraction import ExtractionIssue

ONGOING = re.compile(r"\b(?:candidate|currently pursuing|in progress|ongoing|expected|"
                     r"υποψηφι\w*|σε εξελιξη|αναμεν\w*|εκπον\w*)\b")
AWARD = re.compile(r"\b(?:awarded|conferred|graduated|earned|completed|obtained|"
                   r"απονεμηθηκε|ολοκληρωθηκε|ολοκληρωσ\w*|απεκτησ\w*|ελαβ\w*|πτυχιουχ\w*)\b")
UNCERTAIN = re.compile(r"\b(?:not|never|no|incomplete|withdrew|withdrawn|discontinued|"
                       r"talk|seminar|workshop|δεν|χωρισ|διεκοψ\w*|σεμιναρι\w*|ομιλια)\b")


def check_degree_status(extraction):
    result = extraction.model_copy(deep=True)
    for i, degree in enumerate(result.degrees):
        evidence = " ".join(e.excerpt for e in degree.evidence)
        normalized = unicodedata.normalize("NFD", evidence.casefold())
        text = " ".join("".join(c for c in normalized if not unicodedata.combining(c)).split())
        ongoing = bool(ONGOING.search(text))
        award = bool(AWARD.search(text))
        if (UNCERTAIN.search(text) or (ongoing and award)
                or (degree.degree_status == "COMPLETED" and not award)
                or (degree.degree_status == "IN_PROGRESS" and not ongoing)):
            degree.degree_status = "UNKNOWN"
        if degree.degree_status == "UNKNOWN":
            path = f"degrees[{i}].degree_status"
            if not any(issue.field_path == path for issue in result.issues):
                result.issues.append(ExtractionIssue(
                    field_path=path, issue_type="UNVERIFIED",
                    explanation="Confirm degree status against the source before approval."))
        if ongoing and degree.end_year is not None:
            degree.end_year = None
            result.issues.append(ExtractionIssue(
                field_path=f"degrees[{i}].end_year", issue_type="AMBIGUOUS",
                explanation="An expected year cannot establish graduation. Check the original excerpt."))
    return result
