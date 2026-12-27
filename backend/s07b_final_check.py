"""S07B exit checks. Read only on project databases. Optional fresh archive rehearsals."""
import argparse
from pathlib import Path
import tempfile
from uuid import uuid4

from alembic.config import Config
from alembic.script import ScriptDirectory
from dotenv import dotenv_values
from sqlalchemy.engine import make_url

from s07b_preflight import ROOT, TEST, backup, binaries, require, target
from s07b_publication_migration import connect
from s07b_restore_check import restore, snapshot


CHAIN = ("404545d3e09d", "72cbe81a9d04", "8d34e6c1a920", "a6c53720bfe1",
         "b71e309ad264", "c92df64a710e", "d3e870ba426f", "e4a712bc5930", "f51ad20ce684", "a27e164b850c")
HEAD = CHAIN[-1]
DEV = "academic_platform"
TRIGGERS = {
    ("users", "s07b_user_modified"),
    ("submission_snapshots", "protect_submission_snapshot"),
    ("evidence_reviews", "protect_evidence_reviews"),
    ("position_requirement_versions", "authorize_requirement_versions"),
    ("position_requirement_versions", "protect_requirement_versions"),
    ("position_requirement_versions", "check_position_lock"),
    ("position_requirement_locks", "create_position_lock"),
    ("position_requirement_locks", "protect_position_lock"),
}
# Primary keys, unique constraints, foreign keys and checks added on the five new tables.
EXPECTED = {
    "credential_documents": (1, 4, 5, 1),
    "submission_snapshots": (1, 0, 1, 1),
    "evidence_reviews": (1, 1, 4, 4),
    "position_requirement_versions": (1, 1, 2, 2),
    "position_requirement_locks": (1, 0, 2, 0),
}


def verify(url):
    major, counts = snapshot(url, HEAD)
    require(len(counts) == 37, f"{url.database} has {len(counts)} public tables, expected 37")
    with connect(url).connect() as conn:
        sql = conn.exec_driver_sql
        sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        require(sql("SELECT current_database()").scalar_one() == url.database, "Wrong target")
        actual = set(sql("""
            SELECT c.relname, t.tgname FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid
            WHERE c.relnamespace='public'::regnamespace AND NOT t.tgisinternal
            AND t.tgenabled IN ('O','A')
        """).all())
        require(TRIGGERS <= actual, f"Missing or disabled triggers {sorted(TRIGGERS - actual)}")
        rows = sql("""
            SELECT c.relname, k.contype, count(*) FROM pg_constraint k
            JOIN pg_class c ON c.oid=k.conrelid
            WHERE c.relnamespace='public'::regnamespace AND k.convalidated
            GROUP BY c.relname, k.contype
        """).all()
        totals = {(table, kind): n for table, kind, n in rows}
        for table, expected in EXPECTED.items():
            found = tuple(totals.get((table, k), 0) for k in "pufc")
            require(found == expected, f"{table} constraint counts {found}, expected {expected}")
        indexes = sql("""
            SELECT c.relname, i.indisvalid AND i.indisready FROM pg_index i
            JOIN pg_class c ON c.oid=i.indexrelid WHERE c.relnamespace='public'::regnamespace
        """).all()
        require(all(valid for _, valid in indexes), "Invalid or incomplete public index")
        require("ix_credential_documents_document_id" in dict(indexes), "Missing document index")
    print(f"{url.database} | {HEAD} | {len(counts)} tables | {len(indexes)} valid indexes | "
          f"{len(TRIGGERS)} triggers | constraint checks passed")
    return major, counts


def rehearse(url, archive, major, counts):
    name = "s07b_final_" + uuid4().hex
    require(name not in (DEV, TEST, url.database), "Wrong rehearsal target")
    with connect(url.set(database="postgres"), isolation_level="AUTOCOMMIT").connect() as admin:
        sql = admin.exec_driver_sql
        require(sql("SELECT current_database()").scalar_one() == "postgres", "Wrong maintenance DB")
        print("Creating temporary database", name, flush=True)
        sql(f'CREATE DATABASE "{name}" TEMPLATE template0')
        try:
            restore(url, archive, name, binaries(major)[1])
            require(verify(url.set(database=name))[1] == counts, "Restored table counts differ")
        finally:
            sql(f'DROP DATABASE "{name}"')
            print("Removed temporary database", name)
    print(url.database, "| restore rehearsal passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", action="store_true", help="Back up both and rehearse isolated restores")
    args = parser.parse_args()
    require(Path.cwd().resolve() == ROOT, "Run from backend")
    cfg = Config(str(ROOT / "alembic.ini"))
    scripts = ScriptDirectory.from_config(cfg)
    require(scripts.get_heads() == [HEAD], "Unexpected Alembic head")
    for previous, revision in zip(CHAIN, CHAIN[1:]):
        require(scripts.get_revision(revision).down_revision == previous, "Unexpected migration chain")
    print("All S07B and S07C migrations form one chain")
    jobs = []
    for label, file, name in (("development", ".env", DEV), ("test", ".env.test", TEST)):
        url = make_url(dotenv_values(ROOT / file)["DATABASE_URL"])
        require(target(url)[2] == name, "Unexpected database name")
        if name == DEV:
            require(target(make_url(cfg.get_main_option("sqlalchemy.url"))) == target(url),
                    "Alembic and development targets differ")
        major, counts = verify(url)
        jobs.append((label, url, major, counts))
    if args.backup:
        folder = Path(tempfile.mkdtemp(prefix="AcademicPlatform_S07B_Final_", dir=Path.home()))
        print("Private backup directory:", folder, flush=True)
        for label, url, major, counts in jobs:
            backup(url, major, folder, label)
            rehearse(url, folder / (label + ".dump"), major, counts)
    print("S07B database checks passed")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        cause = getattr(exc, "orig", exc)
        raise SystemExit(f"STOP - {type(exc).__name__} SQLSTATE {getattr(cause, 'pgcode', None)}") from None
