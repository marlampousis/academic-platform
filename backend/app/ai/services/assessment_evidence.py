"""Separate committee prompt data from the private evidence version audit."""
from app.ai.services.evidence_summary import summarize_link


KINDS = {
    "degrees": "degree",
    "publications": "publication",
    "research_projects": "research_project",
    "teaching_experience": "teaching_experience",
}


def assessment_evidence(payload, allowed, rows):
    """Use one latest finding per eligible membership, record and document."""
    membership_ids = set()
    latest = {}
    for row in rows:
        member = row["membership_id"]
        membership_ids.add(member)
        if row["review_id"] is None:
            continue
        key = (row["kind"], row["credential_id"], row["document_id"], member)
        if key not in latest or row["version"] > latest[key]["version"]:
            latest[key] = row

    attached = {d["id"] for d in payload["documents"]}
    summaries, versions = [], []
    for collection, kind in KINDS.items():
        for record in payload[collection]:
            rid = record["id"]
            if (collection, rid) not in allowed:
                raise ValueError("Unexpected academic evidence")
            for doc in record["document_ids"] or [None]:
                if doc is not None and doc not in attached:
                    raise ValueError("Evidence link outside the submission")
                findings = []
                for member in sorted(membership_ids):
                    review = latest.get((kind, rid, doc, member))
                    findings.append(review["status"] if review else None)
                    if review:
                        versions.append({"review_id": review["review_id"], "version": review["version"]})
                summaries.append({"collection": collection, "record_id": rid, "document_id": doc,
                                  "status": summarize_link(doc, findings)})
    return {"summaries": summaries, "review_versions": versions,
            "eligible_membership_ids": sorted(membership_ids)}
