"""Append-only requirements approved by active SUPER_ADMIN users. No backfill."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "e4a712bc5930"
down_revision = "d3e870ba426f"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "position_requirement_versions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("position_id", sa.Integer, sa.ForeignKey("academic_positions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("approved_by", sa.Integer, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("statement_timestamp()")),
        sa.Column("payload", JSONB, nullable=False),
        sa.UniqueConstraint("position_id", "version", name="uq_position_requirement_version"),
        sa.CheckConstraint("version > 0", name="ck_requirement_version_positive"),
        sa.CheckConstraint("""
            (payload->'schema_version' = '1'::jsonb
             AND payload #> '{source,position_id}' = to_jsonb(position_id)
             AND payload #> '{position_requirements,position_id}' = to_jsonb(position_id)
             AND payload #>> '{source,title}' = payload #>> '{position_requirements,position_title}'
             AND length(btrim(payload #>> '{source,title}')) > 0
             AND length(btrim(payload #>> '{source,description}')) > 0
             AND jsonb_typeof(payload #> '{position_requirements,requirements}') = 'array'
             AND payload #> '{position_requirements,requirements}' <> '[]'::jsonb) IS TRUE
        """, name="ck_requirement_version_payload"),
    )
    op.execute("""
        CREATE FUNCTION guard_requirement_versions() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP <> 'INSERT' THEN
                RAISE EXCEPTION 'Approved requirements are append-only' USING ERRCODE = '23514';
            END IF;
            PERFORM 1 FROM users u JOIN roles r ON r.id = u.role_id
              WHERE u.id = NEW.approved_by AND u.is_active AND r.code = 'SUPER_ADMIN'
              FOR SHARE OF u, r;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'An active SUPER_ADMIN is required' USING ERRCODE = '23514';
            END IF;
            NEW.approved_at := statement_timestamp();
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("""
        CREATE TRIGGER authorize_requirement_versions BEFORE INSERT
        ON position_requirement_versions FOR EACH ROW
        EXECUTE FUNCTION guard_requirement_versions()
    """)
    op.execute("""
        CREATE TRIGGER protect_requirement_versions BEFORE UPDATE OR DELETE OR TRUNCATE
        ON position_requirement_versions FOR EACH STATEMENT
        EXECUTE FUNCTION guard_requirement_versions()
    """)


def downgrade():
    op.execute("LOCK TABLE position_requirement_versions IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM position_requirement_versions) THEN
                RAISE EXCEPTION 'Refusing to discard approved requirements';
            END IF;
        END $$;
    """)
    op.drop_table("position_requirement_versions")
    op.execute("DROP FUNCTION guard_requirement_versions()")
