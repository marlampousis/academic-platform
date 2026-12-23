"""Preserve unknown degree status and add optional thesis information."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY


revision = "8d34e6c1a920"
down_revision = "72cbe81a9d04"
branch_labels = None
depends_on = None

CHECKS = {
    "ck_degrees_status": "degree_status IN ('UNKNOWN', 'IN_PROGRESS', 'COMPLETED')",
    "ck_degrees_thesis_title": "thesis_title IS NULL OR length(btrim(thesis_title)) > 0",
    "ck_degrees_thesis_abstract": "thesis_abstract IS NULL OR length(btrim(thesis_abstract)) BETWEEN 1 AND 20000",
    "ck_degrees_thesis_keywords": "thesis_keywords IS NULL OR (array_ndims(thesis_keywords) = 1 AND cardinality(thesis_keywords) BETWEEN 1 AND 30 AND array_position(thesis_keywords, NULL) IS NULL)",
}


def upgrade():
    # An end year alone cannot establish that the qualification was awarded.
    op.add_column("degrees", sa.Column("degree_status", sa.String(30),
                                       nullable=False, server_default="UNKNOWN"))
    op.add_column("degrees", sa.Column("thesis_title", sa.String(500)))
    op.add_column("degrees", sa.Column("thesis_abstract", sa.Text()))
    op.add_column("degrees", sa.Column("thesis_keywords", ARRAY(sa.Text())))
    for name, condition in CHECKS.items():
        op.create_check_constraint(name, "degrees", condition)


def downgrade():
    # This removes the new metadata. Rehearse only on disposable copies.
    for name in CHECKS:
        op.drop_constraint(name, "degrees", type_="check")
    for field in ("thesis_keywords", "thesis_abstract", "thesis_title", "degree_status"):
        op.drop_column("degrees", field)
