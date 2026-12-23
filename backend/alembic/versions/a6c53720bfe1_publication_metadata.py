"""Preserve unknown values for historical publication records."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY


revision = "a6c53720bfe1"
down_revision = "8d34e6c1a920"
branch_labels = None
depends_on = None

CHECKS = {
    "ck_publications_status": "publication_status IN ('UNKNOWN', 'SUBMITTED', 'PREPRINT', 'ACCEPTED', 'PUBLISHED', 'RETRACTED')",
    "ck_publications_author_position": "author_position IS NULL OR (authors IS NOT NULL AND author_position BETWEEN 1 AND cardinality(authors))",
    "ck_publications_authors": "authors IS NULL OR (array_ndims(authors) = 1 AND cardinality(authors) > 0 AND array_position(authors, NULL) IS NULL)",
    "ck_publications_keywords": "keywords IS NULL OR (array_ndims(keywords) = 1 AND cardinality(keywords) BETWEEN 1 AND 30 AND array_position(keywords, NULL) IS NULL)",
}


def upgrade():
    op.add_column("publications", sa.Column("publication_status", sa.String(30),
                                            nullable=False, server_default="UNKNOWN"))
    op.add_column("publications", sa.Column("authors", ARRAY(sa.Text())))
    op.add_column("publications", sa.Column("author_position", sa.Integer()))
    op.add_column("publications", sa.Column("is_corresponding_author", sa.Boolean()))
    op.add_column("publications", sa.Column("keywords", ARRAY(sa.Text())))
    op.add_column("publications", sa.Column("peer_reviewed", sa.Boolean()))
    for name, condition in CHECKS.items():
        op.create_check_constraint(name, "publications", condition)


def downgrade():
    # Downgrade discards the six added fields. Rehearse on temporary copies only.
    for name in CHECKS:
        op.drop_constraint(name, "publications", type_="check")
    for field in ("peer_reviewed", "keywords", "is_corresponding_author",
                  "author_position", "authors", "publication_status"):
        op.drop_column("publications", field)
