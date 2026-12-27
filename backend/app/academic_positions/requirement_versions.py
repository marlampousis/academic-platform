"""Approved requirement snapshots. Use prepare_requirement_version before inserting."""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from app.core.database import Base


class PositionRequirementVersion(Base):
    __table__ = sa.Table(
        "position_requirement_versions", Base.metadata,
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


class PositionRequirementLock(Base):
    """One position represents one recruitment round."""
    __table__ = sa.Table(
        "position_requirement_locks", Base.metadata,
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
