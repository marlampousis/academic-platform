"""Read-only check for the first C01 submission, before admin review."""
import argparse
import hashlib
import json

from s07b_preflight import ROOT, require
from s08_demo import cohort, DEMO
from s08_launch import demo_url, verify

TYPES = {"degrees": "PHD_DEGREE", "publications": "PUBLICATION_LIST",
         "teaching_experience": "TEACHING_CERTIFICATE", "research_projects": "RESEARCH_STATEMENT"}
HASHES = json.loads((ROOT / "demo/s08_hashes.json").read_text())


def check_snapshot(evidence, contents, aid, pid, profile, hashes=HASHES):
    person = cohort()[0]
    require(evidence["application_id"] == aid and evidence["position_id"] == pid
            and evidence["profile"]["id"] == profile and evidence["schema_version"] == 1
            and evidence["profile"]["specialization"] == person["profile"]["specialization"],
            "Unexpected snapshot identity or specialization")
    documents = evidence["documents"]
    require(len(documents) == len(contents) == 5, "Expected five saved files")
    ids = {}
    for doc, data in zip(documents, contents):
        code = doc["document_type_code"]
        name = f"C01_{code}.pdf"
        require(doc["file_name"] == name and len(data) == doc["size_bytes"]
                and hashlib.sha256(data).hexdigest() == hashes.get(name),
                "Saved file differs from C01 kit")
        ids[code] = doc["id"]
    require(set(ids) == set(TYPES.values()) | {"CV"} and len(set(ids.values())) == 5,
            "Unexpected document types or duplicate IDs")
    for group, code in TYPES.items():
        expected = person["records"][group]
        rows = evidence[group]
        require(len(expected) == len(rows) == len({row["id"] for row in rows}),
                f"Unexpected {group} count")
        for record in expected:
            matches = [r for r in rows if all(r.get(k) == v for k,v in record.items())]
            require(len(matches) == 1 and matches[0]["document_ids"] == [ids[code]],
                    f"Check {group} values and links")


def main():
    from dotenv import dotenv_values
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("application_id", type=int)
    parser.add_argument("position_id", type=int)
    args = parser.parse_args()
    aid, pid = args.application_id, args.position_id
    url = demo_url(make_url(dotenv_values(ROOT / ".env.test")["DATABASE_URL"]))
    engine = create_engine(url, isolation_level="REPEATABLE READ")
    with engine.connect() as conn:
        verify(conn)
        def query(statement):
            return conn.execute(text(statement), {"aid": aid})
        row = query("""
            SELECT a.status, a.user_id, a.profile_id, a.position_id, a.submitted_at
            FROM public.applications a JOIN public.users u ON u.id=a.user_id
            WHERE a.id=:aid AND u.email='thesis.c01@example.org'
        """).one_or_none()
        require(row is not None and row.position_id == pid, "Wrong C01 application or position")
        print(f"{DEMO} | application {aid} | position {pid} | {row.status} | read-only")
        require(row.status == "SUBMITTED" and row.submitted_at is not None,
                "Expected SUBMITTED before administrative review. Check the dashboard.")
        snapshot = query("""
            SELECT evidence, file_contents FROM public.submission_snapshots WHERE application_id=:aid
        """).one_or_none()
        require(snapshot is not None, "Missing snapshot")
        check_snapshot(snapshot.evidence, snapshot.file_contents, aid, pid, row.profile_id)
        print("Snapshot OK | 5 kit PDFs | 9 academic records | 9 exact evidence links")
        events = query("""
            SELECT previous_status, new_status, changed_by
            FROM public.application_status_history WHERE application_id=:aid
        """).all()
        require(events == [("DRAFT", "SUBMITTED", row.user_id)],
                "Expected one candidate submission event. Check API version. Do not resubmit.")
        print("History OK | DRAFT -> SUBMITTED | C01")
        print("C01 submission check passed")


if __name__ == "__main__":
    main()
