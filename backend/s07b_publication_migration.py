"""Rehearse publication metadata on fresh local copies. Choose one local target explicitly."""
import argparse
import os
from pathlib import Path
import tempfile
from uuid import uuid4

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from dotenv import dotenv_values
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from s07b_preflight import ROOT, TEST, backup, binaries, require, target
from s07b_restore_check import snapshot, restore


BASE = "8d34e6c1a920"
HEAD = "a6c53720bfe1"
DEV = "academic_platform"
FIELDS = {"publication_status", "authors", "author_position", "is_corresponding_author",
          "keywords", "peer_reviewed"}


def connect(url, **options):
    return create_engine(url, poolclass=NullPool, connect_args={"connect_timeout": 5}, **options)


def config_for(url):
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False).replace("%", "%%"))
    scripts = ScriptDirectory.from_config(cfg)
    require(scripts.get_heads() == [HEAD] and scripts.get_revision(HEAD).down_revision == BASE,
            "Unexpected migration chain")
    return cfg


def publications(conn):
    return conn.exec_driver_sql("""
        SELECT id, profile_id, title, abstract, publication_type, publication_year,
               doi, journal_name, conference_name, publisher, citation_count,
               openalex_id, orcid_work_id FROM public.publications ORDER BY id
    """).all()


def step(url, name, before, after, counts, *, test=False, original=None):
    if original is not None:
        require(not test and name == DEV and before == BASE and after == HEAD,
                "Unsafe development upgrade")
    elif test:
        require(name == TEST and before == BASE and after == HEAD, "Unsafe test upgrade")
    else:
        require(name.startswith("s07b_publication_"), "Only temporary copies can be rehearsed")
    require(target(url)[2] == name, "Wrong migration target")
    cfg = config_for(url)
    with connect(url).begin() as conn:
        sql = conn.exec_driver_sql
        require(sql("SELECT current_database()").scalar_one() == name, "Wrong connection")
        sql("SET LOCAL lock_timeout = '5s'")
        sql("SET LOCAL search_path TO public")
        sql("LOCK TABLE public.alembic_version, public.publications IN ACCESS EXCLUSIVE MODE")
        require(sql("SELECT version_num FROM public.alembic_version").scalar_one() == before,
                "Unexpected starting revision")
        old = publications(conn)
        if original is not None:
            require(old == original, "Development publications changed since backup preparation")
        cfg.attributes["connection"] = conn
        action = command.upgrade if after == HEAD else command.downgrade
        action(cfg, after)
        require(sql("SELECT version_num FROM public.alembic_version").scalar_one() == after,
                "Unexpected ending revision")
        require(publications(conn) == old, "Original publication data changed")
        columns = {c["name"] for c in inspect(conn).get_columns("publications", schema="public")}
        if after == HEAD:
            require(FIELDS <= columns, "Missing publication fields")
            invalid = sql("""
                SELECT count(*) FROM public.publications WHERE publication_status IS DISTINCT FROM 'UNKNOWN'
                OR authors IS NOT NULL OR author_position IS NOT NULL OR keywords IS NOT NULL
                OR is_corresponding_author IS NOT NULL OR peer_reviewed IS NOT NULL
            """).scalar_one()
            require(invalid == 0, "Incorrect legacy defaults")
        else:
            require(FIELDS.isdisjoint(columns), "Rollback left publication fields behind")
    require(snapshot(url, after)[1] == counts, "Table counts changed")
    print(f"{name} | {after} | {len(old)} publications preserved | {len(counts)} table counts match")


def rehearse(url, archive, major, counts):
    name = "s07b_publication_" + uuid4().hex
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
            original = publications(conn)
        print(f"Verified {TEST} at {HEAD} | {DEV} at {BASE} | publications {len(original)}")
        folder = Path(tempfile.mkdtemp(prefix="AcademicPlatform_Publications_", dir=Path.home()))
        print("Private backup directory:", folder, flush=True)
        backup(dev, major, folder, "development")
        rehearse(dev, folder / "development.dump", major, counts)
        step(dev, DEV, BASE, HEAD, counts, original=original)
        with connect(dev).connect() as conn:
            require(publications(conn) == original, "Persisted publication data mismatch")
        print(f"Development verified | {HEAD} | {len(original)} publications preserved")
        return
    os.environ["DATABASE_URL"] = test.render_as_string(hide_password=False)
    config_for(test)
    jobs = []
    for label, url in (("development", dev), ("test", test)):
        major, counts = snapshot(url, BASE)
        print(f"{url.database} | {BASE} | publications {counts['publications']}")
        jobs.append((label, url, major, counts))
    folder = Path(tempfile.mkdtemp(prefix="AcademicPlatform_Publications_", dir=Path.home()))
    print("Private backup directory:", folder, flush=True)
    for label, url, major, counts in jobs:
        backup(url, major, folder, label)
    for label, url, major, counts in jobs:
        rehearse(url, folder / (label + ".dump"), major, counts)
    print("Both publication migration rehearsals passed.")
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
