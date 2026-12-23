"""One-time S07B.2 development upgrade. Default mode is read-only."""
import argparse
import os
from pathlib import Path
import tempfile

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from dotenv import dotenv_values
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url

from s07b_preflight import BASE, ROOT, TEST, backup, require, target
from s07b_restore_check import HEAD

DEV = "academic_platform"


def revision(conn, expected):
    sql = conn.exec_driver_sql
    require(sql("SELECT current_database()").scalar_one() == expected, "Wrong database")
    return sql("SELECT version_num FROM public.alembic_version").scalar_one()


def snapshot(conn):
    sql = conn.exec_driver_sql
    quote = conn.dialect.identifier_preparer.quote_identifier
    counts = {
        name: sql(f"SELECT count(*) FROM public.{quote(name)}").scalar_one()
        for name in inspect(conn).get_table_names(schema="public")
    }
    users = sql("SELECT id, first_name, last_name, email, hashed_password, role_id "
                "FROM public.users ORDER BY id").all()
    return counts, users


def verify(conn, original, initial=False):
    require(revision(conn, DEV) == HEAD, "Revision check failed")
    require(snapshot(conn) == original, "Account data or table counts changed")
    columns = {c["name"] for c in inspect(conn).get_columns("users", schema="public")}
    require({"is_active", "created_at", "updated_at", "last_login_at"} <= columns,
            "Missing account fields")
    if initial:
        invalid = conn.exec_driver_sql("""
            SELECT count(*) FROM public.users WHERE is_active IS NOT TRUE
            OR created_at IS NOT NULL OR updated_at IS NOT NULL OR last_login_at IS NOT NULL
        """).scalar_one()
        require(invalid == 0, "Incorrect legacy account defaults")


def run(engine, url, config, apply):
    with engine.connect() as conn:
        conn.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        current = revision(conn, DEV)
        require(current in (BASE, HEAD), "Unexpected development revision")
        original = snapshot(conn)
        major = conn.exec_driver_sql("SHOW server_version_num").scalar_one()
        print(f"{DEV} | revision {current} | users {len(original[1])} | tables {len(original[0])}")
        if current == HEAD:
            verify(conn, original)
            print("Already upgraded. No changes made.")
            return
        if not apply:
            print("Ready for development upgrade. No changes made.")
            return

    folder = Path(tempfile.mkdtemp(prefix="AcademicPlatform_PreUpgrade_", dir=Path.home()))
    print("Private backup directory:", folder, flush=True)
    backup(url, int(major) // 10000, folder, "development")
    with engine.begin() as conn:
        sql = conn.exec_driver_sql
        require(revision(conn, DEV) == BASE, "Development revision changed")
        sql("SET LOCAL lock_timeout = '5s'")
        sql("SET LOCAL search_path TO public")
        sql("LOCK TABLE public.alembic_version, public.users IN ACCESS EXCLUSIVE MODE")
        require(revision(conn, DEV) == BASE and snapshot(conn) == original,
                "Development data changed during backup")
        config.attributes["connection"] = conn
        command.upgrade(config, HEAD)
        verify(conn, original, initial=True)
    print("Upgrade committed. Checking persisted data.", flush=True)
    with engine.connect() as conn:
        verify(conn, original, initial=True)
    print(f"Development verified | {HEAD} | {len(original[1])} accounts preserved | "
          f"{len(original[0])} table counts match")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Back up and upgrade development")
    args = parser.parse_args()
    require(Path.cwd().resolve() == ROOT, "Run from backend")
    url = make_url(dotenv_values(ROOT / ".env")["DATABASE_URL"])
    test = make_url(dotenv_values(ROOT / ".env.test")["DATABASE_URL"])
    config = Config(str(ROOT / "alembic.ini"))
    require(target(url)[2] == DEV and target(test)[2] == TEST, "Wrong database configuration")
    require(target(make_url(config.get_main_option("sqlalchemy.url"))) == target(url),
            "Alembic and development targets differ")
    if "DATABASE_URL" in os.environ:
        require(target(make_url(os.environ["DATABASE_URL"])) == target(url),
                "DATABASE_URL overrides development")
    os.environ["EMAIL_ENABLED"] = "false"
    scripts = ScriptDirectory.from_config(config)
    require(scripts.get_heads() == [HEAD] and scripts.get_revision(HEAD).down_revision == BASE,
            "Unexpected migration chain")
    with create_engine(test, connect_args={"connect_timeout": 5}).connect() as conn:
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        require(revision(conn, TEST) == HEAD, "Test migration missing")
        print(f"{TEST} | verified {HEAD}")
    run(create_engine(url, connect_args={"connect_timeout": 5}), url, config, args.apply)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        orig = getattr(exc, "orig", None)
        code = getattr(orig, "pgcode", None) or getattr(orig, "sqlstate", None)
        raise SystemExit(f"STOP - {type(exc).__name__} SQLSTATE {code}") from None
