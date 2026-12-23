"""Revocable sessions and shared authentication counters."""
from alembic import op
import sqlalchemy as sa

revision = "c431_security"
down_revision = "b112_operations"


def upgrade():
    op.add_column("users", sa.Column("session_key", sa.String(64)))
    op.create_table("login_limits",
        sa.Column("bucket", sa.String(64), primary_key=True),
        sa.Column("expires", sa.Integer(), nullable=False, index=True),
        sa.Column("hits", sa.Integer(), nullable=False))


def downgrade():
    op.drop_table("login_limits")
    with op.batch_alter_table("users") as table:
        table.drop_column("session_key")
