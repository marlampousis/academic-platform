"""Local S08 cohort. No arguments = offline preview, --check = read only."""
import argparse
import getpass
import os
import secrets
import sys
import warnings

from s07b_preflight import ROOT, TEST, require, target
from s08_inventory import HEAD

DEMO = "academic_platform_s08"
ADMIN = "thesis.admin@example.org"
REFERENCE = ("institutions", "departments", "academic_ranks", "employment_types",
             "position_statuses", "document_types")
EXPECTED = {"users": 29, "academic_profiles": 24, "degrees": 18, "publications": 57,
            "teaching_experience": 45, "research_projects": 12}


# Original Thesis_Test_Kit cohort. New statuses describe synthetic claims only.
FIELDS = ["Machine Learning", "Financial Economics", "Digital Humanities"]


def cohort():
    people = []
    for i, subject in enumerate(FIELDS):
        for j in range(8):
            n = 8*i+j+1
            area = FIELDS[(i+1)%3] if j == 5 else subject
            label = ["Μηχανική Μάθηση", "Χρηματοοικονομική", "Ψηφιακές Ανθρωπιστικές Επιστήμες"][i] if j == 6 else area
            count = [4,2,1,3,3,4,2,0][j]
            years = [3,2,2,2,1,2,2,0][j]
            data = dict(degrees=[], publications=[], teaching_experience=[], research_projects=[])
            if j not in (3,7):
                data["degrees"].append(dict(degree_status="COMPLETED", degree_type="PhD", title="PhD – "+label,
                    field_of_study=label, institution_name="Example University",end_year=2020))
            for k, topic in enumerate(["Methods","Applications","Replication","Validation"][:count]):
                title = (["Μέθοδοι","Εφαρμογές"][k] if j == 6 else topic)+" – "+label
                data["publications"].append(dict(title=title,publication_year=2021+k,
                    publication_status="PUBLISHED", publication_type="Journal Article",journal_name="Synthetic Studies", citation_count=0))
            for k in range(2 if j==4 else years):
                y = 2022 + (0 if j==4 else k)
                data["teaching_experience"].append(dict(course_title=f"{label} {k+1}",
                    academic_year=f"{y}-{y+1}",institution_name="Example University",teaching_role="Lecturer"))
            if j in (0,3,5,6):
                data["research_projects"].append(dict(title=label+" – Pilot",role="Researcher",currency="EUR"))
            people.append(dict(email=f"thesis.c{n:02}@example.org",role="CANDIDATE",
                profile=dict(specialization=label) if j!=7 else dict(specialization=None),records=data))
    people.extend(dict(email=f"thesis.r{k:02}@example.org",role="REVIEWER") for k in range(1,5))
    return people



def accounts():
    return cohort() + [{"role": "SUPER_ADMIN", "email": ADMIN}]


def validate_empty(conn, expected):
    require(expected in (TEST, DEMO), "Unexpected database target")
    sql = conn.exec_driver_sql
    require(sql("SELECT current_database()").scalar_one() == expected, "Wrong connection")
    require(sql("SELECT version_num FROM public.alembic_version").all() == [(HEAD,)],
            "Unexpected revision")
    names = {r[0] for r in sql("SELECT tablename FROM pg_tables WHERE schemaname='public'")}
    require(set(EXPECTED).union(REFERENCE, {"roles"}) <= names, "Missing tables")
    quote = conn.dialect.identifier_preparer.quote_identifier
    for name in sorted(names - {"alembic_version", "roles"}):
        require(not sql(f"SELECT EXISTS (SELECT FROM public.{quote(name)})").scalar_one(),
                f"Expected an empty template. Found records in {name}")
    roles = {r[0] for r in sql("SELECT code FROM public.roles")}
    require(roles == {"CANDIDATE", "REVIEWER", "SUPER_ADMIN", "INSTITUTION_ADMIN"},
            "Unexpected role definitions")


def credentials():
    require(sys.stdin.isatty(), "Use an interactive terminal for hidden passwords")
    passwords = {}
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        for role in ("SUPER_ADMIN", "REVIEWER", "CANDIDATE"):
            password = getpass.getpass(f"New disposable {role} password: ")
            require(len(password) >= 12 and len(password.encode()) <= 72 and password.strip(),
                    "Use at least 12 characters and at most 72 UTF-8 bytes")
            require(password not in passwords.values(), "Use different passwords by role")
            require(password == getpass.getpass("Confirm: "), "Passwords differ")
            passwords[role] = password
    return passwords


def seed(conn, passwords):
    from sqlalchemy.orm import Session
    import app.core.model_registry as models
    from app.core.security import hash_password
    from app.auth.router import login
    from app.auth.schemas import LoginRequest
    from app.seed import run_seeders
    from app.users.models import User
    from app.profiles.models import AcademicProfile
    from app.degrees.models import Degree
    from app.publications.models import Publication
    from app.teaching_experience.models import TeachingExperience
    from app.research_projects.models import ResearchProject

    validate_empty(conn, DEMO)
    records = dict(degrees=Degree, publications=Publication,
                   teaching_experience=TeachingExperience, research_projects=ResearchProject)
    sql = conn.exec_driver_sql
    # Seeder and login commits release savepoints only. The caller owns the transaction.
    with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
        for name in REFERENCE:
            result = getattr(run_seeders, "seed_" + name)(db)
            require(not (result or {}).get("missing_institutions"), "Incomplete departments")
            count = sql(f"SELECT count(*) FROM public.{name}").scalar_one()
            require(count > 0, "Empty reference table: " + name)
            print(name, count)
        role_ids = dict(sql("SELECT code, id FROM public.roles").all())
        for person in accounts():
            role = person["role"]
            user = User(email=person["email"], first_name="Synthetic",
                        last_name=person["email"].split("@")[0].split(".")[1].upper(),
                        role_id=role_ids[role], hashed_password=hash_password(passwords[role]))
            db.add(user)
            db.flush()
            if "profile" in person:
                profile = AcademicProfile(user_id=user.id, **person["profile"])
                db.add(profile)
                db.flush()
                for table, rows in person["records"].items():
                    db.add_all(records[table](profile_id=profile.id, **row) for row in rows)
        db.commit()
        for person in accounts():
            request = LoginRequest(email=person["email"], password=passwords[person["role"]])
            require(bool(login(request, db=db).access_token), "Login failed")
    for name, expected in EXPECTED.items():
        require(sql(f"SELECT count(*) FROM public.{name}").scalar_one() == expected,
                "Unexpected row count in " + name)
    require(sql("SELECT count(*) FROM public.users WHERE last_login_at IS NOT NULL").scalar_one()
            == 29, "Incomplete login check")


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true")
    modes.add_argument("--create", action="store_true")
    modes.add_argument("--resume-empty", action="store_true",
                       help="Retry only a previously created, still empty S08 database")
    args = parser.parse_args()
    if not any(vars(args).values()):
        print("Offline preview | 24 candidates | 4 reviewers | 1 synthetic admin")
        print("Planned counts", EXPECTED)
        print("Positions are briefs only:", ", ".join(FIELDS))
        return
    from dotenv import dotenv_values
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    from sqlalchemy.pool import NullPool

    require(os.getenv("EMAIL_ENABLED", "").lower() == "false", "Set EMAIL_ENABLED=false")
    source = make_url(dotenv_values(ROOT / ".env.test")["DATABASE_URL"])
    require(target(source)[2] == TEST, "Only the local test database can be a template")
    demo = source.set(database=DEMO)
    os.environ.update(DATABASE_URL=demo.render_as_string(hide_password=False),
                      SECRET_KEY=secrets.token_urlsafe(48), EMAIL_ENABLED="false")

    def connect(url):
        return create_engine(url, poolclass=NullPool, connect_args={"connect_timeout": 5})

    with connect(source).connect() as conn:
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        validate_empty(conn, TEST)
    with connect(source.set(database="postgres")).connect() as admin:
        admin = admin.execution_options(isolation_level="AUTOCOMMIT")
        sql = admin.exec_driver_sql
        require(sql("SELECT current_database()").scalar_one() == "postgres", "Wrong maintenance DB")
        exists = sql("SELECT EXISTS (SELECT FROM pg_database WHERE datname='academic_platform_s08')").scalar_one()
        print(TEST, HEAD, "empty apart from roles and revision | demo exists:", exists)
        if args.check:
            return
        require(exists == args.resume_empty, "Unexpected demo database state. No overwrite.")
        passwords = credentials()
        if args.create:
            sql("CREATE DATABASE academic_platform_s08 TEMPLATE academic_platform_test")
            print("Created", DEMO)
    with connect(demo).begin() as conn:
        conn.exec_driver_sql("SET LOCAL search_path TO public")
        conn.exec_driver_sql("LOCK TABLE public.users IN ACCESS EXCLUSIVE MODE NOWAIT")
        seed(conn, passwords)
    print(DEMO, HEAD, "committed", EXPECTED)
    print("Login handler passed for all 29 accounts. No applications or decisions created.")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        code = getattr(getattr(exc, "orig", None), "pgcode", None)
        raise SystemExit(f"STOP - {type(exc).__name__} SQLSTATE {code}. No automatic cleanup.") from None
