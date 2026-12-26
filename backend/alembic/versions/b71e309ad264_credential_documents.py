"""Live credential evidence links. Never infer links from an existing upload."""
from alembic import op
import sqlalchemy as sa


revision = "b71e309ad264"
down_revision = "a6c53720bfe1"
branch_labels = None
depends_on = None

TARGETS = {
    "degree_id": "degrees",
    "publication_id": "publications",
    "research_project_id": "research_projects",
    "teaching_experience_id": "teaching_experience",
}


def upgrade():
    op.create_table(
        "credential_documents",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("document_id", sa.Integer, sa.ForeignKey("documents.id", ondelete="CASCADE"),
                  nullable=False),
        *(sa.Column(key, sa.Integer, sa.ForeignKey(table + ".id", ondelete="CASCADE"))
          for key, table in TARGETS.items()),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("num_nonnulls(degree_id, publication_id, research_project_id, teaching_experience_id) = 1",
                           name="ck_evidence_single_target"),
        *(sa.UniqueConstraint(key, "document_id", name="uq_evidence_" + key) for key in TARGETS),
    )
    op.create_index("ix_credential_documents_document_id", "credential_documents", ["document_id"])


def downgrade():
    op.execute("LOCK TABLE credential_documents IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM credential_documents) THEN
                RAISE EXCEPTION 'Cannot drop populated credential evidence links';
            END IF;
        END $$;
    """)
    op.drop_table("credential_documents")
