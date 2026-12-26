"""Append-only findings on submitted credential evidence."""
from alembic import op
import sqlalchemy as sa


revision = "d3e870ba426f"
down_revision = "c92df64a710e"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "evidence_reviews",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("application_id", sa.Integer, sa.ForeignKey(
            "submission_snapshots.application_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("assignment_id", sa.Integer, sa.ForeignKey(
            "committee_applications.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reviewer_id", sa.Integer, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("membership_id", sa.Integer, sa.ForeignKey(
            "committee_members.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("role_in_committee", sa.String(30), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("credential_id", sa.Integer, nullable=False),
        sa.Column("document_id", sa.Integer, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("rejection_reason", sa.String(2000)),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("statement_timestamp()")),
        sa.UniqueConstraint("assignment_id", "application_id", "kind", "credential_id",
                            "document_id", "reviewer_id", "version", name="uq_evidence_review_version"),
        sa.CheckConstraint("version > 0 AND credential_id > 0 AND document_id > 0",
                           name="ck_review_positive"),
        sa.CheckConstraint("kind IN ('degree','publication','research_project','teaching_experience')",
                           name="ck_review_kind"),
        sa.CheckConstraint("role_in_committee IN ('CHAIR','MEMBER','SECRETARY')", name="ck_review_role"),
        sa.CheckConstraint("""
            (status = 'VERIFIED' AND rejection_reason IS NULL) OR
            (status = 'REJECTED' AND rejection_reason IS NOT NULL AND length(btrim(rejection_reason, ' ' || chr(9) || chr(10) || chr(13))) > 0)
        """, name="ck_review_reason"),
    )
    op.execute("""
        CREATE FUNCTION protect_evidence_reviews() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Evidence reviews are append-only' USING ERRCODE = '23514';
        END;
        $$;
    """)
    op.execute("""
        CREATE TRIGGER protect_evidence_reviews
        BEFORE UPDATE OR DELETE OR TRUNCATE ON evidence_reviews
        FOR EACH STATEMENT EXECUTE FUNCTION protect_evidence_reviews()
    """)


def downgrade():
    op.execute("LOCK TABLE evidence_reviews IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM evidence_reviews) THEN
                RAISE EXCEPTION 'Refusing to discard verification history';
            END IF;
        END $$;
    """)
    op.drop_table("evidence_reviews")
    op.execute("DROP FUNCTION protect_evidence_reviews()")
