"""Freeze a position's approved version on its first submitted match. No backfill."""
from alembic import op
import sqlalchemy as sa

revision = "f51ad20ce684"
down_revision = "e4a712bc5930"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "position_requirement_locks",
        sa.Column("position_id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("application_id", sa.Integer, sa.ForeignKey("applications.id", ondelete="RESTRICT"),
                  nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("statement_timestamp()")),
        sa.ForeignKeyConstraint(["position_id", "version"],
                                ["position_requirement_versions.position_id",
                                 "position_requirement_versions.version"], ondelete="RESTRICT"),
    )
    op.execute("""
        CREATE FUNCTION guard_requirement_lock() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP <> 'INSERT' THEN
                RAISE EXCEPTION 'Requirement lock is permanent' USING ERRCODE = '23514';
            END IF;
            PERFORM 1 FROM academic_positions WHERE id = NEW.position_id FOR UPDATE;
            IF TG_TABLE_NAME = 'position_requirement_versions' THEN
                IF EXISTS (SELECT 1 FROM position_requirement_locks WHERE position_id=NEW.position_id) THEN
                    RAISE EXCEPTION 'Position requirements are locked' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END IF;
            PERFORM 1 FROM applications
                WHERE id=NEW.application_id AND position_id=NEW.position_id
                AND submitted_at IS NOT NULL AND status IN ('SUBMITTED','UNDER_REVIEW','ELIGIBLE')
                FOR SHARE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Submitted application required' USING ERRCODE = '23514';
            END IF;
            IF NEW.version IS DISTINCT FROM (
                SELECT max(version) FROM position_requirement_versions WHERE position_id=NEW.position_id
            ) THEN
                RAISE EXCEPTION 'Current approval required' USING ERRCODE = '23514';
            END IF;
            NEW.locked_at := statement_timestamp();
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("""CREATE TRIGGER check_position_lock BEFORE INSERT ON position_requirement_versions
                  FOR EACH ROW EXECUTE FUNCTION guard_requirement_lock()""")
    op.execute("""CREATE TRIGGER create_position_lock BEFORE INSERT ON position_requirement_locks
                  FOR EACH ROW EXECUTE FUNCTION guard_requirement_lock()""")
    op.execute("""CREATE TRIGGER protect_position_lock BEFORE UPDATE OR DELETE OR TRUNCATE
                  ON position_requirement_locks FOR EACH STATEMENT EXECUTE FUNCTION guard_requirement_lock()""")


def downgrade():
    op.execute("LOCK TABLE position_requirement_locks IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM position_requirement_locks) THEN
            RAISE EXCEPTION 'Refusing to discard frozen matching requirements';
        END IF;
    END $$""")
    op.execute("DROP TRIGGER check_position_lock ON position_requirement_versions")
    op.drop_table("position_requirement_locks")
    op.execute("DROP FUNCTION guard_requirement_lock()")
