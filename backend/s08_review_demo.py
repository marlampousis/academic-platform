"""One controlled review exercise on the isolated C08 profile. No AI or email."""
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


def suggestions():
    from app.ai.schemas.extraction import AcademicCVExtraction

    def evidence(i):
        return [dict(source_id=LABEL, excerpt=SOURCE[i])]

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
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
                db.execute(text("SET TRANSACTION READ ONLY"))
            require(db.execute(text("SELECT current_database(), version_num FROM public.alembic_version")).one()
                    == (DEMO, HEAD), "Unexpected database or revision")
            lock = " FOR UPDATE OF p" if args.create else ""
            uid, pid = db.execute(text("""
                SELECT u.id, p.id FROM public.users u
                JOIN public.academic_profiles p ON p.user_id=u.id
                JOIN public.roles r ON r.id=u.role_id
                WHERE u.email=:email AND u.is_active AND r.code='CANDIDATE'
            """ + lock), {"email": EMAIL}).one()
            rows = db.execute(text("""
                SELECT a.id, a.status, a.version FROM public.ai_artifacts a
                JOIN public.ai_runs r ON r.id=a.run_id
                WHERE a.owner_user_id=:uid AND r.user_id=:uid AND r.model_name=:label
            """), dict(uid=uid, label=LABEL)).all()
            counts = {table: db.execute(text(f"SELECT count(*) FROM public.{table} WHERE profile_id=:pid"),
                                        {"pid": pid}).scalar_one()
                      for table in ("degrees", "publications", "research_projects", "teaching_experience")}
            print(DEMO, EMAIL, counts)
            require(len(rows) <= 1, "Multiple exercises found")
            if rows:
                print("Exercise ID, status, version:", tuple(rows[0]))
                return
            require(not any(counts.values()), "Expected the original sparse C08 profile")
            if not args.create:
                print("Ready. No changes made.")
                return
            import app.core.model_registry
            from app.ai.services.persistence_service import create_ai_run, save_extraction_artifact
            from app.ai.models import utc_now
            run = create_ai_run(db, user_id=uid, task_type="CV_EXTRACTION",
                                provider="synthetic", model_name=LABEL)
            run.status = "SUCCEEDED"
            run.completed_at = utc_now()
            item = save_extraction_artifact(db, run=run, owner_user_id=uid, extraction=suggestions(),
                                            source_id=LABEL, cv_text="\n".join(SOURCE))
            aid = item.id
        print("Created synthetic review exercise. Extraction artifact ID:", aid)


if __name__ == "__main__":
    main()
