"""Account status and activity timestamps. Preserve unknown historical dates."""
from alembic import op
import sqlalchemy as sa


revision = "72cbe81a9d04"
down_revision = "404545d3e09d"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("is_active", sa.Boolean(), nullable=False,
                                    server_default=sa.true()))
    for field in ("created_at", "updated_at", "last_login_at"):
        op.add_column("users", sa.Column(field, sa.DateTime(timezone=True), nullable=True))

    # Set defaults only after adding the columns so legacy dates remain unknown.
    for field in ("created_at", "updated_at"):
        op.alter_column("users", field, server_default=sa.text("CURRENT_TIMESTAMP"))

    op.execute("""
        CREATE FUNCTION public.s07b_user_modified() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF ROW(NEW.first_name, NEW.last_name, NEW.email, NEW.hashed_password,
                   NEW.role_id, NEW.is_active) IS DISTINCT FROM
               ROW(OLD.first_name, OLD.last_name, OLD.email, OLD.hashed_password,
                   OLD.role_id, OLD.is_active) THEN
                NEW.updated_at := statement_timestamp();
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER s07b_user_modified BEFORE UPDATE ON public.users
        FOR EACH ROW EXECUTE FUNCTION public.s07b_user_modified()
    """)


def downgrade():
    # Downgrading discards account status and dates. Rehearse on copies only.
    op.execute("DROP TRIGGER s07b_user_modified ON public.users")
    op.execute("DROP FUNCTION public.s07b_user_modified()")
    for field in ("last_login_at", "updated_at", "created_at", "is_active"):
        op.drop_column("users", field)
