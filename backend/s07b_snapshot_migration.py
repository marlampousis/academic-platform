"""Back up and rehearse submission snapshots. Apply only to an explicitly selected target."""
import argparse
import os
from pathlib import Path
import tempfile
from uuid import uuid4

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from dotenv import dotenv_values
from sqlalchemy import inspect
from sqlalchemy.engine import make_url

from s07b_preflight import ROOT, TEST, backup, binaries, require, target
from s07b_restore_check import snapshot, restore
from s07b_publication_migration import connect


BASE = "b71e309ad264"
HEAD = "c92df64a710e"
DEV = "academic_platform"
TABLE = "submission_snapshots"


def config_for(url):
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False).replace("%", "%%"))
    scripts = ScriptDirectory.from_config(cfg)
    require(scripts.get_heads() == [HEAD] and scripts.get_revision(HEAD).down_revision == BASE,
            "Unexpected migration chain")
    return cfg


def documents(conn):
    return conn.exec_driver_sql("""
        SELECT id, user_id, profile_id, document_type_id, file_path, upload_status
        FROM public.documents ORDER BY id
    """).all()


def step(url, name, before, after, counts, *, test=False, original=None):
    if original is not None:
        require(not test and name == DEV and before == BASE and after == HEAD,
                "Unsafe development upgrade")
    elif test:
        require(name == TEST and before == BASE and after == HEAD, "Unsafe test upgrade")
    else:
        require(name.startswith("s07b_snapshot_"), "Only temporary copies can be rehearsed")
    require(target(url)[2] == name, "Wrong migration target")
    cfg = config_for(url)
    with connect(url).begin() as conn:
        sql = conn.exec_driver_sql
        require(sql("SELECT current_database()").scalar_one() == name, "Wrong connection")
        sql("SET LOCAL lock_timeout = '5s'")
        sql("SET LOCAL search_path TO public")
        sql("LOCK TABLE public.alembic_version, public.documents IN ACCESS EXCLUSIVE MODE")
        require(sql("SELECT version_num FROM public.alembic_version").scalar_one() == before,
                "Unexpected starting revision")
        old = documents(conn)
        if original is not None:
            require(old == original, "Development documents changed since backup preparation")
        cfg.attributes["connection"] = conn
        action = command.upgrade if after == HEAD else command.downgrade
        action(cfg, after)
        require(sql("SELECT version_num FROM public.alembic_version").scalar_one() == after,
                "Unexpected ending revision")
        require(documents(conn) == old, "Original evidence data changed")
        schema = inspect(conn)
        require(schema.has_table(TABLE, schema="public") == (after == HEAD), "Incorrect snapshot table state")
        if after == HEAD:
            require(sql("SELECT count(*) FROM public.submission_snapshots").scalar_one() == 0,
                    "Unexpected legacy snapshots")
            require(len(schema.get_foreign_keys(TABLE)) == 1, "Missing application reference")
            require(schema.get_pk_constraint(TABLE)["constrained_columns"] == ["application_id"],
                    "Missing uniqueness guard")
            require(len(schema.get_check_constraints(TABLE)) == 1, "Missing payload guard")
            require(sql("""
                SELECT count(*) FROM pg_trigger
                WHERE tgrelid = 'public.submission_snapshots'::regclass
                AND tgname = 'protect_submission_snapshot' AND tgenabled = 'O'
            """).scalar_one() == 1, "Missing snapshot protection")
    expected = {**counts, TABLE: 0} if after == HEAD else counts
    require(snapshot(url, after)[1] == expected, "Table counts changed")
    print(f"{name} | {after} | {len(old)} documents preserved | {len(expected)} table counts match")


def rehearse(url, archive, major, counts):
    name = "s07b_snapshot_" + uuid4().hex
    require(name not in (DEV, TEST, url.database), "Unsafe temporary name")
    copy = url.set(database=name)
    with connect(url.set(database="postgres"), isolation_level="AUTOCOMMIT").connect() as admin:
        sql = admin.exec_driver_sql
        require(sql("SELECT current_database()").scalar_one() == "postgres", "Wrong maintenance DB")
        print("Creating temporary database", name, flush=True)
        sql(f'CREATE DATABASE "{name}" TEMPLATE template0')
        try:
            restore(url, archive, name, binaries(major)[1])
            require(snapshot(copy, BASE)[1] == counts, "Restore counts differ")
            for before, after in ((BASE, HEAD), (HEAD, BASE), (BASE, HEAD)):
                step(copy, name, before, after, counts)
        finally:
            sql(f'DROP DATABASE "{name}"')
            print("Removed temporary database", name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--upgrade-development", action="store_true",
                       help="After passing test regression, back up, rehearse and upgrade development")
    group.add_argument("--upgrade-test", action="store_true",
                        help="After both rehearsals, apply the upgrade only to academic_platform_test")
    args = parser.parse_args()
    require(Path.cwd().resolve() == ROOT, "Run from backend")
    os.environ["EMAIL_ENABLED"] = "false"
    dev = make_url(dotenv_values(ROOT / ".env")["DATABASE_URL"])
    test = make_url(dotenv_values(ROOT / ".env.test")["DATABASE_URL"])
    require(target(dev)[2] == DEV and target(test)[2] == TEST, "Wrong database configuration")
    if args.upgrade_development:
        require(target(make_url(Config(str(ROOT / "alembic.ini")).get_main_option("sqlalchemy.url")))
                == target(dev), "Development and Alembic targets differ")
        if "DATABASE_URL" in os.environ:
            require(target(make_url(os.environ["DATABASE_URL"])) == target(dev),
                    "Environment overrides development")
        os.environ["DATABASE_URL"] = dev.render_as_string(hide_password=False)
        config_for(dev)
        snapshot(test, HEAD)
        major, counts = snapshot(dev, BASE)
        with connect(dev).connect() as conn:
            original = documents(conn)
        print(f"Verified {TEST} at {HEAD} | {DEV} at {BASE} | documents {len(original)}")
        folder = Path(tempfile.mkdtemp(prefix="AcademicPlatform_Snapshots_", dir=Path.home()))
        print("Private backup directory:", folder, flush=True)
        backup(dev, major, folder, "development")
        rehearse(dev, folder / "development.dump", major, counts)
        step(dev, DEV, BASE, HEAD, counts, original=original)
        with connect(dev).connect() as conn:
            require(documents(conn) == original, "Persisted evidence data mismatch")
        print(f"Development verified | {HEAD} | {len(original)} documents preserved")
        return
    os.environ["DATABASE_URL"] = test.render_as_string(hide_password=False)
    config_for(test)
    jobs = []
    for label, url in (("development", dev), ("test", test)):
        major, counts = snapshot(url, BASE)
        print(f"{url.database} | {BASE} | documents {counts['documents']}")
        jobs.append((label, url, major, counts))
    folder = Path(tempfile.mkdtemp(prefix="AcademicPlatform_Snapshots_", dir=Path.home()))
    print("Private backup directory:", folder, flush=True)
    for label, url, major, counts in jobs:
        backup(url, major, folder, label)
    for label, url, major, counts in jobs:
        rehearse(url, folder / (label + ".dump"), major, counts)
    print("Both snapshot migration rehearsals passed.")
    if args.upgrade_test:
        step(test, TEST, BASE, HEAD, jobs[1][3], test=True)
        print(f"Test database ready | {TEST} | {HEAD}")
    print("Development remains at", BASE)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        orig = getattr(exc, "orig", None)
        code = getattr(orig, "pgcode", None) or getattr(orig, "sqlstate", None)
        raise SystemExit(f"STOP - {type(exc).__name__} SQLSTATE {code}") from None
