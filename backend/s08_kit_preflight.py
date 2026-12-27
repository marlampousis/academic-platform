"""S08 companion kit preflight. Read-only counts, never seed or start FastAPI."""
import os

from s07b_preflight import ROOT, TEST, require, target
from s08_inventory import HEAD


def inspect_test(conn):
    sql = conn.exec_driver_sql
    sql("SET TRANSACTION READ ONLY")
    sql("SET LOCAL statement_timeout = '10s'")
    require(sql("SELECT current_database()").scalar_one() == TEST, "Wrong database")
    require(sql("SELECT version_num FROM public.alembic_version").all() == [(HEAD,)],
            "Unexpected migration revision")
    print(TEST, HEAD, "read-only")
    roles = dict(sql("""
        SELECT r.code, count(u.id) FILTER (WHERE u.is_active)
        FROM public.roles r LEFT JOIN public.users u ON u.role_id = r.id
        GROUP BY r.code ORDER BY r.code
    """).all())
    print("Active users by role", roles)
    for name in ("users", "academic_profiles", "institutions", "departments",
                 "academic_ranks", "employment_types", "position_statuses",
                 "document_types", "academic_positions", "applications",
                 "evaluation_committees", "submission_snapshots"):
        print(name, sql(f'SELECT count(*) FROM public."{name}"').scalar_one())
    collisions = sql(r"""
        SELECT count(*) FROM public.users
        WHERE lower(email) ~ '^thesis[.](c(0[1-9]|1[0-9]|2[0-4])|r0[1-4])@example[.]org$'
    """).scalar_one()
    print("Kit email collisions", collisions)
    for role in ("CANDIDATE", "REVIEWER", "SUPER_ADMIN"):
        if role not in roles:
            print("Missing role", role)
    if not roles.get("SUPER_ADMIN"):
        print("No active test SUPER_ADMIN")
    print("Inspection only. No changes made. Confirm isolation before loading data.")


def main():
    from dotenv import dotenv_values
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url

    require(os.getenv("EMAIL_ENABLED", "").lower() == "false", "Set EMAIL_ENABLED=false")
    url = make_url(dotenv_values(ROOT / ".env.test")["DATABASE_URL"])
    require(target(url)[2] == TEST, "Expected local academic_platform_test")
    engine = create_engine(url, isolation_level="REPEATABLE READ",
                           connect_args={"connect_timeout": 5})
    try:
        with engine.connect() as conn:
            inspect_test(conn)
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        cause = getattr(exc, "orig", exc)
        raise SystemExit(f"STOP - {type(exc).__name__} SQLSTATE {getattr(cause, 'pgcode', None)}") from None
