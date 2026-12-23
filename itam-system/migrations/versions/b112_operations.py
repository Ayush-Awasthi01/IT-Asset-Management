"""Scope operators, persist attachments and serialize open workflows."""
from alembic import op
import sqlalchemy as sa

revision = "b112_operations"
down_revision = "41d5aee7ccec"


def upgrade():
    with op.batch_alter_table("users") as table:
        table.add_column(sa.Column("unit_id", sa.Integer()))
        table.create_foreign_key("fk_user_unit", "units", ["unit_id"], ["id"])
        table.add_column(sa.Column("must_change_password", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_table("documents", sa.Column("path", sa.String(255), primary_key=True),
                    sa.Column("content", sa.LargeBinary(), nullable=False))
    for name, table, condition in [
        ("uq_open_assignment", "asset_assignments", "active"),
        ("uq_open_repair", "maintenance_records", "status = 'Open'"),
    ]:
        op.create_index(name, table, ["asset_id"], unique=True,
                        sqlite_where=sa.text(condition), postgresql_where=sa.text(condition))


def downgrade():
    op.drop_index("uq_open_repair", table_name="maintenance_records")
    op.drop_index("uq_open_assignment", table_name="asset_assignments")
    op.drop_table("documents")
    with op.batch_alter_table("users") as table:
        table.drop_constraint("fk_user_unit", type_="foreignkey")
        table.drop_column("unit_id")
        table.drop_column("must_change_password")
