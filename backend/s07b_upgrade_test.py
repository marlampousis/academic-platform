"""Apply the rehearsed account migration to the local test database only."""
import os

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from dotenv import dotenv_values
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url

from s07b_preflight import BASE, ROOT, TEST, require, target
from s07b_restore_check import HEAD


def main():
    url = make_url(dotenv_values(ROOT / ".env.test")["DATABASE_URL"])
    require(target(url)[2] == TEST, "Only academic_platform_test is allowed")
    development = make_url(dotenv_values(ROOT / ".env")["DATABASE_URL"])
    require(target(development)[2] != TEST, "Development points to test")
    raw = url.render_as_string(hide_password=False)
    os.environ.update(DATABASE_URL=raw, EMAIL_ENABLED="false")
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", raw.replace("%", "%%"))
    scripts = ScriptDirectory.from_config(config)
    require(scripts.get_heads() == [HEAD] and scripts.get_revision(HEAD).down_revision == BASE,
            "Unexpected migration chain")
    engine = create_engine(url, connect_args={"connect_timeout": 5})
    with engine.begin() as conn:
        sql = conn.exec_driver_sql
        require(sql("SELECT current_database()").scalar_one() == TEST, "Wrong database")
        sql("SET LOCAL lock_timeout = '5s'")
        sql("LOCK TABLE public.alembic_version IN ACCESS EXCLUSIVE MODE")
        old = sql("SELECT version_num FROM public.alembic_version").scalar_one()
        require(old in (BASE, HEAD), "Unexpected starting revision")
        users = sql("SELECT count(*) FROM public.users").scalar_one()
        print(f"Verified {TEST} | revision {old} | users {users}", flush=True)
        if old == BASE:
            config.attributes["connection"] = conn
            command.upgrade(config, HEAD)
        require(sql("SELECT version_num FROM public.alembic_version").scalar_one() == HEAD,
                "Migration revision mismatch")
        columns = {c["name"] for c in inspect(conn).get_columns("users", schema="public")}
        require({"is_active", "created_at", "updated_at", "last_login_at"} <= columns,
                "Missing account fields")
        require(sql("SELECT count(*) FROM public.users").scalar_one() == users,
                "Unexpected user count change")
    print(f"Test database ready | {TEST} | revision {HEAD}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        orig = getattr(exc, "orig", None)
        code = getattr(orig, "pgcode", None) or getattr(orig, "sqlstate", None)
        raise SystemExit(f"STOP - {type(exc).__name__} SQLSTATE {code}") from None
