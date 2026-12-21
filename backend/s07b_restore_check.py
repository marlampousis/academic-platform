"""Restore only trusted S07B dumps to fresh local databases and compare row counts."""
import argparse
import os
from pathlib import Path
import subprocess
from uuid import uuid4

from s07b_preflight import BASE, ROOT, TEST, binaries, require, target


def snapshot(url):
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
        require(versions == [BASE], f"Unexpected revision in {name}")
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


def rehearse(admin, url, archive, expected, tool):
    name = "s07b_check_" + uuid4().hex
    require(name not in (url.database, TEST, "postgres"), "Unsafe target")
    print("Creating temporary database", name, flush=True)
    admin.exec_driver_sql(f'CREATE DATABASE "{name}" TEMPLATE template0')
    try:
        restore(url, archive, name, tool)
        _, actual = snapshot(url.set(database=name))
        require(actual == expected, f"{archive.name} table or row counts differ. Check for recent writes.")
        print(f"{archive.name} | revision {BASE} | users {actual['users']} | {len(actual)} table counts match")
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
    folder = parser.parse_args().folder.resolve()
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
            rehearse(admin, url, archive, counts, tool)
    print("Both restore rehearsals passed.")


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
