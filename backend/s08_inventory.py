"""S08.1 local inventory. Run from backend. No application startup or seeders."""
from s07b_preflight import ROOT, require, target

HEAD = "a27e164b850c"
DATABASE = "academic_platform"
TABLES = (
    "institutions", "departments", "academic_ranks", "employment_types",
    "position_statuses", "document_types", "roles", "users", "academic_profiles",
    "degrees", "publications", "research_projects", "teaching_experience",
    "documents", "credential_documents", "academic_positions", "applications",
    "evaluation_committees", "committee_members", "committee_applications",
    "submission_snapshots", "evidence_reviews", "position_requirement_versions",
    "evaluation_results",
)


def inventory(conn):
    sql = conn.exec_driver_sql
    sql("SET TRANSACTION READ ONLY")
    sql("SET LOCAL statement_timeout = '10s'")
    require(sql("SELECT current_database()").scalar_one() == DATABASE,
            "Unexpected database")
    require(sql("SELECT version_num FROM public.alembic_version").all() == [(HEAD,)],
            "Unexpected migration revision")
    print(DATABASE, HEAD, "read-only")
    tables = {row[0] for row in sql(
        "SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname = 'public'"
    )}
    for name in TABLES:
        # Only the fixed table names above enter the query.
        count = (sql(f'SELECT count(*) FROM public."{name}"').scalar_one()
                 if name in tables else "absent")
        print(name, count)
    print("System role | active accounts | inactive accounts")
    for role, active, inactive in sql("""
        SELECT r.code, count(*) FILTER (WHERE u.is_active),
               count(*) FILTER (WHERE NOT u.is_active)
        FROM public.roles r LEFT JOIN public.users u ON u.role_id = r.id
        GROUP BY r.code ORDER BY r.code
    """):
        print(role, active, inactive, sep=" | ")
    for label, query in (
        ("Committee role", "SELECT role_in_committee, count(*) FROM public.committee_members"),
        ("Application status", "SELECT status, count(*) FROM public.applications"),
    ):
        for value, count in sql(query + " GROUP BY 1 ORDER BY 1"):
            print(label, value, count, sep=" | ")


def main():
    from dotenv import dotenv_values
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url

    url = make_url(dotenv_values(ROOT / ".env")["DATABASE_URL"])
    require(target(url)[2] == DATABASE, "Expected local development database")
    engine = create_engine(url, isolation_level="REPEATABLE READ",
                           connect_args={"connect_timeout": 5})
    try:
        with engine.connect() as conn:
            inventory(conn)
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        cause = getattr(exc, "orig", exc)
        raise SystemExit(f"STOP - {type(exc).__name__} SQLSTATE {getattr(cause, 'pgcode', None)}") from None
