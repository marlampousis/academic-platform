"""Report gaps and possible duplicates without deleting records or evidence."""
import re
import unicodedata

from app.ai.schemas.extraction import ExtractionIssue

DOI_PREFIX = r"^(https?://(dx\.)?doi\.org/|doi:)[ ]*"


def doi_key(value):
    return re.sub(DOI_PREFIX, "", (value or "").strip().lower())


def words(value):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", value or "").casefold()))


def identities(group, row):
    if group == "publications":
        if doi_key(row.doi):
            yield ("doi", doi_key(row.doi))
        yield ("title", words(row.title), row.publication_year)
    elif group == "degrees":
        yield (words(row.degree_type), words(row.title), words(row.institution_name), row.end_year)
    elif group == "research_projects":
        if (row.project_identifier or "").strip():
            yield ("id", row.project_identifier.strip().casefold())
        yield ("title", words(row.title), row.start_date)
    else:
        yield (words(row.course_title), words(row.institution_name), row.academic_year)


def review_flags(extraction):
    result = extraction.model_copy(deep=True)
    flagged = {(issue.field_path, issue.issue_type) for issue in result.issues}

    def add(path, kind, message):
        if (path, kind) not in flagged:
            result.issues.append(ExtractionIssue(field_path=path, issue_type=kind, explanation=message))
            flagged.add((path, kind))

    for group, fields in {
        "degrees": (),
        "publications": ("publication_year",),
        "research_projects": ("funding_amount", "funding_organization"),
        "teaching_experience": ("academic_year",),
    }.items():
        seen = {}
        for index, row in enumerate(getattr(result, group)):
            path = f"{group}[{index}]"
            for field in fields:
                value = getattr(row, field)
                if value is None or (isinstance(value, str) and not value.strip()):
                    add(f"{path}.{field}", "MISSING", f"Check {field.replace('_', ' ')} against the CV.")
            if group == "degrees" and row.degree_status == "COMPLETED" and row.end_year is None:
                add(path + ".end_year", "MISSING", "Check the year of graduation.")
            for identity in identities(group, row):
                first = seen.setdefault(identity, index)
                if first != index:
                    add(path, "AMBIGUOUS", f"Possible duplicate of {group} #{first + 1}. Compare both excerpts.")
    return result
