"""Restore only trusted S07B dumps to fresh local databases and compare row counts."""
import argparse
import os
from pathlib import Path
import subprocess
from uuid import uuid4

from s07b_preflight import BASE, ROOT, TEST, binaries, require, target


HEAD = "72cbe81a9d04"


def snapshot(url, revision=BASE):
    from sqlalchemy import create_engine, inspect
    from sqlalchemy.pool import NullPool

    engine = create_engine(url, poolclass=NullPool, connect_args={"connect_timeout": 5})
    with engine.connect() as conn:
        conn.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        name, version = conn.exec_driver_sql(
            "SELECT current_database(), current_setting('server_version_num')::int"
        ).one()
        require(name == url.database, "Wrong connection target")
        versions = conn.exec_driver_sql("SELECT version_num FROM public.alembic_version").scalars().all()
        require(versions == [revision], f"Unexpected revision in {name}")
        quote = engine.dialect.identifier_preparer.quote_identifier
        counts = {
            table: conn.exec_driver_sql(f"SELECT count(*) FROM public.{quote(table)}").scalar_one()
            for table in inspect(conn).get_table_names(schema="public")
        }
        require("users" in counts, "Missing users table")
        return version // 10000, counts


def restore(url, archive, name, tool):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PG")}
    if url.password is not None:
        env["PGPASSWORD"] = url.password
    env["PGCONNECT_TIMEOUT"] = "5"
    subprocess.run([
        tool, "--host", url.host, "--port", str(url.port or 5432),
        "--username", url.username, "--no-password", "--dbname", name,
        "--single-transaction", "--exit-on-error", "--no-owner", "--no-privileges",
        str(archive),
    ], env=env, check=True, stderr=subprocess.PIPE)


def check_accounts(engine, original, upgraded):
    from sqlalchemy import inspect

    with engine.connect() as conn:
        sql = conn.exec_driver_sql
        columns = {c["name"] for c in inspect(conn).get_columns("users", schema="public")}
        fields = {"created_at", "updated_at", "last_login_at", "is_active"}
        rows = sql("SELECT id, first_name, last_name, email, hashed_password, role_id "
                   "FROM public.users ORDER BY id").all()
        if original is not None:
            require(original == rows, "Original account data changed")
        if not upgraded:
            require(columns.isdisjoint(fields), "Unexpected account columns at baseline")
            return rows

        require(fields <= columns, "Account columns missing")
        require(sql("""
            SELECT count(*) FROM public.users WHERE is_active IS NOT TRUE
            OR created_at IS NOT NULL OR updated_at IS NOT NULL OR last_login_at IS NOT NULL
        """).scalar_one() == 0, "Incorrect legacy account defaults")
        # These synthetic writes are rolled back when this connection closes.
        role_id = sql("""
            INSERT INTO public.roles (code, name) VALUES ('S07B_PROBE', 'S07B probe')
            RETURNING id
        """).scalar_one()
        uid, active, created, modified, login = sql(f"""
            INSERT INTO public.users (first_name, last_name, email, hashed_password, role_id)
            VALUES ('S07B', 'Probe', '{uuid4().hex}@example.test', 'disabled', {int(role_id)})
            RETURNING id, is_active, created_at, updated_at, last_login_at
        """).one()
        require(active and created and created.tzinfo and modified and modified.tzinfo
                and login is None, "Incorrect new account defaults")
        sql(f"UPDATE public.users SET updated_at=NULL WHERE id={int(uid)}")
        sql(f"UPDATE public.users SET last_login_at=now() WHERE id={int(uid)}")
        require(sql(f"SELECT updated_at FROM public.users WHERE id={int(uid)}").scalar_one()
                is None, "Login changed modification timestamp")
        stamp = sql(f"UPDATE public.users SET is_active=false WHERE id={int(uid)} "
                    "RETURNING updated_at").scalar_one()
        require(stamp and stamp.tzinfo, "Account change did not update timestamp")
        conn.rollback()


def migration_cycle(url, expected):
    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool
    import re

    require(re.fullmatch(r"s07b_check_[0-9a-f]{32}", url.database), "Unsafe migration target")
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False).replace("%", "%%"))
    require(ScriptDirectory.from_config(config).get_heads() == [HEAD], "Unexpected migration head")
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as conn:
        require(conn.exec_driver_sql("SELECT current_database()").scalar_one() == url.database,
                "Unexpected rehearsal target")
    original = check_accounts(engine, None, False)
    for action, revision in ((command.upgrade, HEAD), (command.downgrade, BASE),
                             (command.upgrade, HEAD)):
        action(config, revision)
        require(snapshot(url, revision)[1] == expected, "Table counts changed during migration")
        check_accounts(engine, original, revision == HEAD)
        print(f"{action.__name__} {revision} | account checks and table counts passed")


def rehearse(admin, url, archive, expected, tool, migrate=False):
    name = "s07b_check_" + uuid4().hex
    require(name not in (url.database, TEST, "postgres"), "Unsafe target")
    print("Creating temporary database", name, flush=True)
    admin.exec_driver_sql(f'CREATE DATABASE "{name}" TEMPLATE template0')
    try:
        restore(url, archive, name, tool)
        _, actual = snapshot(url.set(database=name))
        require(actual == expected, f"{archive.name} table or row counts differ. Check for recent writes.")
        print(f"{archive.name} | revision {BASE} | users {actual['users']} | {len(actual)} table counts match")
        if migrate:
            migration_cycle(url.set(database=name), expected)
    finally:
        # Only reached after our CREATE succeeded. Never force-disconnect sessions.
        admin.exec_driver_sql(f'DROP DATABASE "{name}"')
        print("Removed temporary database", name)


def main():
    from dotenv import dotenv_values
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    from sqlalchemy.pool import NullPool

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--migration", action="store_true", help="Exercise upgrade, downgrade and upgrade on copies")
    args = parser.parse_args()
    folder = args.folder.resolve()
    require(folder.is_dir() and folder.name.startswith("AcademicPlatform_S07B_"),
            "Provide the backup directory created by s07b_preflight.py")
    jobs = []
    for label, config, dbname in (("development", ".env", "academic_platform"),
                                  ("test", ".env.test", TEST)):
        archive = folder / (label + ".dump")
        require(archive.is_file() and not archive.is_symlink(), f"Missing or linked {label} dump")
        url = make_url(dotenv_values(ROOT / config)["DATABASE_URL"])
        require(target(url)[2] == dbname, f"Unexpected {label} database")
        major, counts = snapshot(url)
        jobs.append((url, archive, counts, binaries(major)[1]))

    for url, archive, counts, tool in jobs:
        engine = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT",
                               poolclass=NullPool, connect_args={"connect_timeout": 5})
        with engine.connect() as admin:
            require(admin.exec_driver_sql("SELECT current_database()").scalar_one() == "postgres",
                    "Unexpected maintenance database")
            rehearse(admin, url, archive, counts, tool, args.migration)
    print("Both restore rehearsals passed.")
    if args.migration:
        print("Both migration rehearsals passed.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError:
        raise SystemExit("STOP - pg_restore failed. Check PostgreSQL versions and archive integrity.") from None
    except Exception as exc:
        orig = getattr(exc, "orig", None)
        code = getattr(orig, "pgcode", None) or getattr(orig, "sqlstate", None)
        hint = " Check CREATEDB permission." if code == "42501" else ""
        raise SystemExit(f"STOP - {type(exc).__name__} SQLSTATE {code}.{hint}") from None
