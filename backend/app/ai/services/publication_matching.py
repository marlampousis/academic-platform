"""Publication safeguards for advisory matching. Leave stored records intact."""
import re
import unicodedata

from app.ai.schemas.matching import MatchFinding, RequirementCategory
from app.publications.schemas import normalize_doi


def publication_records(records):
    """Send one representative per normalized DOI. Flag conflicting declarations."""
    groups = {}
    for row in sorted(records, key=lambda item: item["id"]):
        try:
            doi = normalize_doi(row.get("doi"))
        except ValueError:
            doi = None
        # A missing or malformed DOI does not establish identity.
        key = ("doi", doi) if doi else ("record", row["id"])
        groups.setdefault(key, []).append(row)

    visible, hidden, conflicts = [], set(), set()
    for group in groups.values():
        first = group[0].copy()
        if len(group) > 1:
            hidden.update(item["id"] for item in group[1:])
            fields = ("publication_status", "peer_reviewed", "author_position",
                      "is_corresponding_author", "author_count", "publication_year", "title")
            if any(len({item.get(k) for item in group}) > 1 for k in fields):
                first["conflicting_records"] = True
                conflicts.add(first["id"])
        visible.append(first)
    return visible, hidden, conflicts


def _text(value):
    # Greek final sigma also folds to σ in the patterns below.
    return "".join(ch for ch in unicodedata.normalize("NFD", value.casefold())
                   if not unicodedata.combining(ch))


def _reason(req, papers):
    if not papers:
        return "No publication record was cited."
    wording = _text(req.description + " " + req.source_excerpt)
    if any(p.publication_status != "PUBLISHED" for p in papers):
        return "At least one cited work lacks a PUBLISHED declaration. Check the permitted publication stages."
    if re.search(r"peer[\s-]*review|με κριτεσ|κριση απο ομοτιμ", wording):
        if any(p.peer_reviewed is not True for p in papers):
            return "Peer review is missing or not declared for a cited work."
    if re.search(r"first[\s-]*author|πρωτ\w* συγγραφ", wording):
        if any(p.author_position != 1 for p in papers):
            return "First authorship is not established by the cited records."
    if re.search(r"corresponding[\s-]*author|υπευθυν\w* αλληλογραφ", wording):
        if any(p.is_corresponding_author is not True for p in papers):
            return "Corresponding authorship is not established by the cited records."
    return None


def review_publication_claims(draft, requirements, candidate, hidden, conflicts):
    by_id = {p.id: p for p in candidate.publications}
    criteria = {r.requirement_id: r for r in requirements.requirements}
    for match in draft.matches:
        ids = {ref.record_id for ref in match.evidence if ref.collection.value == "publications"}
        req = criteria[match.requirement_id]
        reason = None
        if ids & (hidden | conflicts):
            reason = "Duplicate or conflicting DOI records require review. Count each work once."
        elif match.finding in (MatchFinding.SUPPORTED, MatchFinding.PARTIALLY_SUPPORTED):
            papers = [by_id[i] for i in ids]
            if any(p.publication_status == "RETRACTED" for p in papers):
                reason = "A cited work is marked as retracted."
            elif req.category == RequirementCategory.PUBLICATION and match.finding == MatchFinding.SUPPORTED:
                reason = _reason(req, papers)
        if reason:
            match.finding = MatchFinding.INSUFFICIENT_EVIDENCE
            match.explanation = reason
            match.uncertainty = "Check the original work and criterion with the committee."
            draft.summary = "Evidence requires human review. See individual findings."
