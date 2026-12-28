"""Recover a full printed title only from that degree's verified evidence."""
import re
import unicodedata

from app.ai.schemas.extraction import ExtractionIssue

TITLE = re.compile(
    r"(?P<kind>Ph\.?D\.?|M\.?Sc\.?|B\.?Sc\.?|M\.?A\.?|B\.?A\.?|"
    r"Doctor of Philosophy|Master of Science|Bachelor of Science|"
    r"Διδακτορικό Δίπλωμα|Μεταπτυχιακό Δίπλωμα Ειδίκευσης|Πτυχίο)"
    r"(?:\s+(?:in|στην|στον|στο|στη|στα)\s+|\s*[•:–—-]\s*)(?P<subject>.+)", re.I)


def key(value):
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def restore_titles(extraction):
    result = extraction.model_copy(deep=True)
    for i, degree in enumerate(result.degrees):
        kind = key(degree.degree_type).replace(".", "")
        if not kind or key(degree.title).replace(".", "") != kind or not degree.field_of_study:
            continue
        candidates = set()
        for source in degree.evidence:
            for line in source.excerpt.splitlines():
                line = line.strip()
                match = TITLE.fullmatch(line)
                if (match and len(line) <= 255
                        and key(match["kind"]).replace(".", "") == kind
                        and key(match["subject"]) == key(degree.field_of_study)):
                    candidates.add(line)
        if len(candidates) == 1:
            original = degree.title
            degree.title = candidates.pop()
            result.issues.append(ExtractionIssue(
                field_path=f"degrees[{i}].title", issue_type="UNVERIFIED",
                explanation=f"Original suggested title: {original}. Check the full title copied from the CV."))
    return result
