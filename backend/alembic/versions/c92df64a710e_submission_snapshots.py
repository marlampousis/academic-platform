"""Preserve one submission per application without reconstructing legacy evidence."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg


revision = "c92df64a710e"
down_revision = "b71e309ad264"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "submission_snapshots",
        sa.Column("application_id", sa.Integer, sa.ForeignKey("applications.id", ondelete="RESTRICT"),
                  primary_key=True, autoincrement=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("statement_timestamp()")),
        sa.Column("evidence", pg.JSONB, nullable=False),
        sa.Column("file_contents", pg.ARRAY(sa.LargeBinary()), nullable=False),
        sa.CheckConstraint("""
            (jsonb_typeof(evidence) = 'object'
             AND evidence->'application_id' = to_jsonb(application_id)
             AND evidence->'schema_version' = '1'::jsonb
             AND jsonb_typeof(evidence->'documents') = 'array'
             AND jsonb_array_length(evidence->'documents') = cardinality(file_contents)
             AND coalesce(array_ndims(file_contents), 1) = 1
             AND array_position(file_contents, NULL) IS NULL) IS TRUE
        """, name="ck_snapshot_identity_files"),
    )
    op.execute("""
        CREATE FUNCTION protect_submission_snapshot() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Submitted evidence is immutable' USING ERRCODE = '23514';
        END;
        $$;
    """)
    op.execute("""
        CREATE TRIGGER protect_submission_snapshot
        BEFORE UPDATE OR DELETE OR TRUNCATE ON submission_snapshots
        FOR EACH STATEMENT EXECUTE FUNCTION protect_submission_snapshot()
    """)


def downgrade():
    op.execute("LOCK TABLE submission_snapshots IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM submission_snapshots) THEN
                RAISE EXCEPTION 'Refusing to discard submitted evidence';
            END IF;
        END $$;
    """)
    op.drop_table("submission_snapshots")
    op.execute("DROP FUNCTION protect_submission_snapshot()")
