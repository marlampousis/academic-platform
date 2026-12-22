"""S07B.2 local preflight. No schema changes. Run from backend."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parent
TEST = "academic_platform_test"
BASE = "404545d3e09d"


def require(condition, message):
    if not condition:
        raise SystemExit("STOP - " + message)


def target(url):
    require(url.get_backend_name() == "postgresql" and
            url.host in ("localhost", "127.0.0.1", "::1") and
            url.database and url.username and not url.query,
            "Expected an explicit local PostgreSQL URL without query options.")
    return url.host, url.port or 5432, url.database


def inspect_db(url):
    from sqlalchemy import create_engine, text

    engine = create_engine(url, connect_args={"connect_timeout": 5})
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            name, version = conn.execute(text(
                "SELECT current_database(), current_setting('server_version_num')::int"
            )).one()
            require(name == url.database, "Database identity mismatch")
            revisions = conn.execute(text("SELECT version_num FROM alembic_version")).scalars().all()
            require(revisions == [BASE], f"Unexpected revision in {name}: {revisions}")
            users, collisions = conn.execute(text("""
                SELECT count(*), (SELECT count(*) FROM (
                    SELECT lower(trim(email)) FROM users
                    GROUP BY lower(trim(email)) HAVING count(*) > 1
                ) AS duplicates) FROM users
            """)).one()
            print(f"{name} | revision {BASE} | users {users} | duplicate email groups {collisions}")
            return version // 10000
    finally:
        engine.dispose()


def binaries(major):
    folder = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "PostgreSQL" / str(major) / "bin"
    dump = folder / "pg_dump.exe"
    if not dump.is_file():
        found = shutil.which("pg_dump")
        require(found, f"Add PostgreSQL {major} bin to PATH for pg_dump and pg_restore.")
        dump = Path(found)
    restore = dump.with_name("pg_restore" + dump.suffix)
    require(restore.is_file(), "Missing pg_restore beside pg_dump.")
    return dump, restore


def backup(url, major, folder, label):
    dump, restore = binaries(major)
    partial = folder / (label + ".partial")
    final = folder / (label + ".dump")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PG")}
    env.update(PGHOST=url.host, PGPORT=str(url.port or 5432), PGUSER=url.username,
               PGDATABASE=url.database, PGCONNECT_TIMEOUT="5")
    if url.password is not None:
        env["PGPASSWORD"] = url.password
    subprocess.run([dump, "--no-password", "--format=custom", "--file", partial],
                   env=env, check=True)
    env.pop("PGPASSWORD", None)
    listing = subprocess.check_output([restore, "--list", partial], env=env)
    require(b"TABLE DATA public users " in listing and b"TABLE DATA public alembic_version " in listing,
            "Expected users and alembic_version data missing from archive.")
    # Decode the entire archive without executing the SQL.
    subprocess.run([restore, "--file", os.devnull, partial], stdout=subprocess.DEVNULL, env=env, check=True)
    partial.rename(final)
    print(f"Archive readable | {final.name} | {final.stat().st_size} bytes")


def main():
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from dotenv import dotenv_values
    from sqlalchemy.engine import make_url

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", action="store_true", help="Create private local database dumps")
    args = parser.parse_args()
    require(Path.cwd().resolve() == ROOT, "Run from backend.")
    config = Config("alembic.ini")
    require(ScriptDirectory.from_config(config).get_heads() == ["72cbe81a9d04"], "Unexpected migration head.")
    app = make_url(dotenv_values(".env")["DATABASE_URL"])
    test = make_url(dotenv_values(".env.test")["DATABASE_URL"])
    migration = make_url(config.get_main_option("sqlalchemy.url"))
    require(target(app) == target(migration), "Alembic and .env targets differ. Check host, port and database.")
    require(target(test)[2] == TEST and app.database != TEST, "Check development and test database names.")
    if "DATABASE_URL" in os.environ:
        require(target(make_url(os.environ["DATABASE_URL"])) == target(app), "DATABASE_URL overrides .env.")
    versions = [inspect_db(url) for url in (app, test)]
    print("Preflight passed")
    if args.backup:
        folder = Path(tempfile.mkdtemp(prefix="AcademicPlatform_S07B_", dir=Path.home()))
        print("Private backup directory:", folder, flush=True)
        for label, url, major in zip(("development", "test"), (app, test), versions):
            backup(url, major, folder, label)
        print("Both archives readable. Restore rehearsal still pending.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Never print connection strings or configuration values from exceptions.
        raise SystemExit(f"STOP - {type(exc).__name__}. Check local configuration and PostgreSQL tools.") from None
