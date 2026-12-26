"""Select a single link from the frozen application, never from a live profile."""

_COLLECTIONS = {
    "degree": "degrees",
    "publication": "publications",
    "research_project": "research_projects",
    "teaching_experience": "teaching_experience",
}


def select_link(payload, *, application_id, kind, credential_id, document_id):
    """Return one credential, document and 1-based PostgreSQL file index or None."""
    collection = _COLLECTIONS.get(kind)
    if not collection or not isinstance(payload, dict):
        return None
    if any(type(n) is not int or n <= 0 for n in (application_id, credential_id, document_id)):
        return None
    if payload.get("schema_version") != 1 or payload.get("application_id") != application_id:
        return None
    records, documents = payload.get(collection), payload.get("documents")
    if not isinstance(records, list) or not isinstance(documents, list):
        return None
    matches = [r for r in records if isinstance(r, dict) and r.get("id") == credential_id]
    if len(matches) != 1:
        return None
    links = matches[0].get("document_ids")
    if not isinstance(links, list) or links.count(document_id) != 1:
        return None
    files = [(i, d) for i, d in enumerate(documents, 1)
             if isinstance(d, dict) and d.get("id") == document_id]
    if len(files) != 1:
        return None
    index, document = files[0]
    return matches[0], document, index
