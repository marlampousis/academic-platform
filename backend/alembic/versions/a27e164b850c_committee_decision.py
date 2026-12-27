"""Preserve committee authority separately from the account recording the decision."""
from alembic import op
import sqlalchemy as sa

revision = "a27e164b850c"
down_revision = "f51ad20ce684"
branch_labels = None
depends_on = None


def upgrade():
    # Historical rows remain unattributed. Never infer authorization from a login.
    op.add_column("evaluation_results", sa.Column(
        "deciding_committee_id", sa.Integer(),
        sa.ForeignKey("evaluation_committees.id", ondelete="RESTRICT")))
    op.add_column("evaluation_results", sa.Column("decision_reference", sa.String(255)))
    op.create_check_constraint(
        "ck_result_committee_record", "evaluation_results",
        "(deciding_committee_id IS NULL AND decision_reference IS NULL) OR "
        "(deciding_committee_id IS NOT NULL AND decision_reference IS NOT NULL "
        "AND length(btrim(decision_reference)) > 0 AND decision <> 'PENDING' "
        "AND decided_by IS NOT NULL AND decided_at IS NOT NULL)",
    )


def downgrade():
    if op.get_bind().execute(sa.text(
        "SELECT EXISTS (SELECT FROM evaluation_results WHERE decision_reference IS NOT NULL)"
    )).scalar_one():
        raise RuntimeError("Cannot discard recorded committee references")
    op.drop_constraint("ck_result_committee_record", "evaluation_results", type_="check")
    op.drop_column("evaluation_results", "decision_reference")
    op.drop_column("evaluation_results", "deciding_committee_id")
