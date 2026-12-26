"""Internal summaries per frozen credential and document, never a hiring verdict."""


def summarize_link(document_id, findings):
    """One latest finding (or None) per currently eligible reviewer."""
    if document_id is None:
        return "DECLARED"
    values = set(findings)
    if not values or values == {None}:
        return "PENDING"
    if values - {"VERIFIED", "REJECTED", None}:
        raise ValueError("Invalid evidence status")
    if {"VERIFIED", "REJECTED"} <= values:
        return "CONFLICTING"
    if None in values:
        return "PARTIALLY_REVIEWED"
    return values.pop()
