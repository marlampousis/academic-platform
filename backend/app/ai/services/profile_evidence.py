"""Conservative bilingual profile suggestions. Keep source records untouched."""
import re
import unicodedata

from app.ai.schemas.extraction import ExtractionIssue

NOTICE = re.compile(
    r"(?:fictional\s+academic\s+record\s+for\s+software\s+testing\s+only|"
    r"φανταστικό\s+βιογραφικό\s+αποκλειστικά\s+για\s+δοκιμές\s+λογισμικού|"
    r"for\s+(?:testing|demonstration)\s+purposes\s+only)[.!]?", re.I)
MARGIN = re.compile(
    r"^[ \t]*(?:(?:page|σελίδα)\s*\d+(?:[ \t]*(?:of|/|από)[ \t]*\d+)?|"
    r"(?:S08[ \t]*/[^\n]*?•[ \t]*)?synthetic CV)[ \t]*$", re.I | re.M)
AREA = re.compile(
    r"^(?:research (?:areas?|interests?|fields?)|ερευνητικά ενδιαφέροντα|"
    r"ερευνητικά πεδία|τομείς έρευνας|ερευνητικοί τομείς)"
    r"(?:\s*[:：–—-]\s*(.*))?$", re.I)


def clean_text(text):
    return MARGIN.sub("", NOTICE.sub("", text)).strip()


def items(text):
    return [s.strip(" \t•.-") for s in re.split(r"[,;•\n]", text) if s.strip(" \t•.-")]


def key(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def declared_areas(source):
    lines = source.splitlines()
    declared = set()
    for i, line in enumerate(lines):
        match = AREA.fullmatch(line.strip())
        if not match:
            continue
        value = match.group(1)
        if not value and i + 1 < len(lines):
            value = lines[i + 1].strip()
        if value and ":" not in value:
            declared.update(key(item) for item in items(value))
    return declared


def check_profile(result, source):
    checked = result.model_copy(deep=True)
    for field in ("biography", "specialization", "research_areas"):
        original = getattr(checked, field)
        if not original:
            continue
        cleaned = clean_text(original)
        if field == "research_areas":
            allowed = declared_areas(source)
            proposed = items(cleaned)
            kept = [item for item in proposed if key(item) in allowed]
            if not kept or kept != proposed:
                cleaned = ", ".join(kept)
        if cleaned != original:
            setattr(checked, field, cleaned or None)
            checked.issues.append(ExtractionIssue(
                field_path=field, issue_type="UNVERIFIED",
                explanation="Check the original CV. A notice or unsupported profile suggestion was removed."))
    return checked
