"""Controlled C08 and C16 review exercises on the isolated demo. No AI or email."""
import argparse
import os

from s07b_preflight import ROOT, require
from s08_launch import DEMO, HEAD, demo_url, verify

EMAIL = "thesis.c08@example.org"
LABEL = "s08-c08-review-v1"
SOURCE = (
    "I attended a talk on doctoral studies at Example University.",
    "Coastal data quality / Synthetic Studies / 2024",
    "Ανάλυση δεδομένων / Example University / 2024-2025 / Lecturer",
)


C16_BIO = "I taught data analysis at Example University in 2024-2025."
EDITOR_LABEL = "s08-c16-editor-v1"


def suggestions(label=LABEL):
    from app.ai.schemas.extraction import AcademicCVExtraction

    def evidence(i):
        return [dict(source_id=label, excerpt=SOURCE[i])]

    return AcademicCVExtraction(
        biography="Fictional academic record for software testing only.",
        research_areas="Coastal data quality",
        degrees=[dict(degree_type="PhD", title="Doctoral studies",
                      institution_name="Example University", evidence=evidence(0))],
        publications=[dict(title="Coastal data quality", journal_name="Synthetic Studies",
                           publication_year=2021, evidence=evidence(1))],
        teaching_experience=[dict(course_title="Ανάλυση δεδομένων", academic_year="2024-2025",
                                  institution_name="Example University", teaching_role="Lecturer",
                                  evidence=evidence(2))],
    )


def check_decisions(payload, label):
    original = suggestions(label).model_dump(mode="json")
    # Frozen C08/C16 artifacts predate the extraction status field.
    if len(payload.get("degrees", [])) == 1 and "degree_status" not in payload["degrees"][0]:
        original["degrees"][0].pop("degree_status", None)
    for group in ("degrees", "publications", "research_projects", "teaching_experience", "biography", "research_areas"):
        require(payload.get(group) == original[group], f"Original {group} changed")
    reviews = payload.get("_candidate_reviews", {})
    require({k: v.get("decision") for k, v in reviews.items()} == {
        "degrees:0": "REJECT", "publications:0": "EDIT", "teaching_experience:0": "ACCEPT"
    }, "Unexpected saved decisions")
    require(reviews["publications:0"]["corrected_data"] == {"publication_year": 2024},
            "Unexpected publication correction")


def verify_reviewed(payload, counts, events, uid, profile, label):
    check_decisions(payload, label)
    require(not any(counts.values()) and not any(profile), "Official records or profile text present")
    require(all(actor == uid for actor, _, _ in events), "Unexpected review actor")
    actions = [action for _, action, _ in events]
    require(set(actions) == {"RECORD_ACCEPT", "RECORD_EDIT", "RECORD_REJECT"},
            "Expected all three decisions and no approval")
    return actions


def verify_saved(payload, publications, teaching, counts, events, uid, profile, label=LABEL, edited=False):
    expected = {"degrees": 0, "publications": 1, "research_projects": 0, "teaching_experience": 1}
    require(counts == expected, "Unexpected academic counts")
    check_decisions(payload, label)
    require([tuple(row[1:]) for row in publications] == [
        ("Coastal data quality", "Synthetic Studies", 2024)], "Wrong saved publication")
    require([tuple(row[1:]) for row in teaching] == [
        ("Ανάλυση δεδομένων", "Example University", "2024-2025", "Lecturer")],
        "Wrong saved teaching record")
    if edited:
        require(label == EDITOR_LABEL and profile[0] == C16_BIO and not profile[1],
                "Expected the C16 manual biography and blank research areas")
    else:
        require(not any(profile), "Expected blank biography and research areas")
    require(all(actor == uid for actor, _, _ in events), "Unexpected review actor")
    actions = [action for _, action, _ in events]
    require({"RECORD_ACCEPT", "RECORD_EDIT", "RECORD_REJECT"} <= set(actions),
            "Incomplete review history")
    require(actions.count("FINAL_APPROVAL") == 1 and actions[-1] == "FINAL_APPROVAL",
            "Expected one final approval as last event")
    require(events[-1][2] == {"status": "APPROVED", "created_records": expected},
            "Approval audit counts differ")
    return actions


def audit(db, text, aid, pid, uid, counts, candidate, label, reviewed, edited):
    def rows(sql):
        return db.execute(text(sql), {"aid": aid, "pid": pid}).all()

    payload = rows("SELECT payload_json FROM public.ai_artifacts WHERE id=:aid")[0][0]
    pubs = rows("SELECT id, title, journal_name, publication_year FROM public.publications WHERE profile_id=:pid")
    courses = rows("SELECT id, course_title, institution_name, academic_year, teaching_role "
                   "FROM public.teaching_experience WHERE profile_id=:pid")
    profile = rows("SELECT biography, research_areas FROM public.academic_profiles WHERE id=:pid")[0]
    events = rows("SELECT reviewer_id, action, after_json FROM public.ai_review_events "
                  "WHERE artifact_id=:aid ORDER BY id")
    if reviewed:
        actions = verify_reviewed(payload, counts, events, uid, profile, label)
        print(candidate, "events:", " -> ".join(actions))
        print("Review verified | 2021 -> 2024 | zero official records | no approval | read-only")
        return
    actions = verify_saved(payload, pubs, courses, counts, events, uid, profile, label, edited)
    print(candidate, "events:", " -> ".join(actions))
    print("Publication ID", pubs[0][0], "| original 2021 | official 2024")
    print("Teaching ID", courses[0][0], "| Greek course and year verified")
    detail = "manual biography verified, research areas blank" if edited else "profile text blank"
    print(candidate, "approval verified | one final approval |", detail, "| read-only")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--create", action="store_true")
    mode.add_argument("--verify-approved", type=int, metavar="ARTIFACT_ID")
    mode.add_argument("--verify-profile", type=int, metavar="ARTIFACT_ID")
    mode.add_argument("--verify-reviewed", type=int, metavar="ARTIFACT_ID")
    parser.add_argument("--candidate", choices=("C08", "C16"), default="C08")
    args = parser.parse_args()
    edited = args.verify_profile is not None
    if edited:
        require(args.candidate == "C16", "Profile exercise requires C16")
        args.verify_approved = args.verify_profile
    email, label = (EMAIL, LABEL) if args.candidate == "C08" else ("thesis.c16@example.org", EDITOR_LABEL)
    from dotenv import dotenv_values
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    from sqlalchemy.orm import Session

    url = demo_url(make_url(dotenv_values(ROOT / ".env.test")["DATABASE_URL"]))
    os.environ.update(DATABASE_URL=url.render_as_string(hide_password=False),
                      EMAIL_ENABLED="false", GOOGLE_API_KEY="", GEMINI_API_KEY="")
    engine = create_engine(url)
    with engine.connect() as conn:
        verify(conn)
        conn.rollback()
        with Session(bind=conn) as db, db.begin():
            if not args.create:
                db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            require(db.execute(text("SELECT current_database(), version_num FROM public.alembic_version")).one()
                    == (DEMO, HEAD), "Unexpected database or revision")
            lock = " FOR UPDATE OF p" if args.create else ""
            uid, pid = db.execute(text("""
                SELECT u.id, p.id FROM public.users u
                JOIN public.academic_profiles p ON p.user_id=u.id
                JOIN public.roles r ON r.id=u.role_id
                WHERE u.email=:email AND u.is_active AND r.code='CANDIDATE'
            """ + lock), {"email": email}).one()
            rows = db.execute(text("""
                SELECT a.id, a.status, a.version FROM public.ai_artifacts a
                JOIN public.ai_runs r ON r.id=a.run_id
                WHERE a.owner_user_id=:uid AND r.user_id=:uid AND r.model_name=:label
            """), dict(uid=uid, label=label)).all()
            counts = {table: db.execute(text(f"SELECT count(*) FROM public.{table} WHERE profile_id=:pid"),
                                        {"pid": pid}).scalar_one()
                      for table in ("degrees", "publications", "research_projects", "teaching_experience")}
            print(DEMO, email, counts)
            require(len(rows) <= 1, "Multiple exercises found")
            reviewed = args.verify_reviewed is not None
            aid = args.verify_reviewed if reviewed else args.verify_approved
            if aid is not None:
                status = "IN_REVIEW" if reviewed else "APPROVED"
                require(rows and rows[0][0] == aid and rows[0][1] == status,
                        f"Expected {args.candidate} artifact {aid} at {status}")
                audit(db, text, aid, pid, uid, counts, args.candidate, label, reviewed, edited)
            if rows:
                print("Exercise ID, status, version:", tuple(rows[0]))
                return
            require(not any(counts.values()), "Expected an empty demo profile")
            if not args.create:
                print("Ready. No changes made.")
                return
            import app.core.model_registry
            from app.ai.services.persistence_service import create_ai_run, save_extraction_artifact
            from app.ai.models import utc_now
            run = create_ai_run(db, user_id=uid, task_type="CV_EXTRACTION",
                                provider="synthetic", model_name=label)
            run.status = "SUCCEEDED"
            run.completed_at = utc_now()
            item = save_extraction_artifact(db, run=run, owner_user_id=uid, extraction=suggestions(label),
                                            source_id=label, cv_text="\n".join(SOURCE))
            aid = item.id
        print("Created synthetic review exercise. Extraction artifact ID:", aid)


if __name__ == "__main__":
    main()
