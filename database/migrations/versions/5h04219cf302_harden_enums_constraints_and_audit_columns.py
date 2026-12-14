"""harden enums constraints and audit columns

Revision ID: 5h04219cf302
Revises: 4g93108bf291
Create Date: 2026-12-15 00:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5h04219cf302'
down_revision: Union[str, Sequence[str], None] = '4g93108bf291'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    # PostgreSQL enum extensions
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TYPE recoverycasestatus ADD VALUE IF NOT EXISTS 'DEFERRED'")
        op.execute("ALTER TYPE recoverycasestatus ADD VALUE IF NOT EXISTS 'ESCALATED'")
        op.execute("ALTER TYPE recoveryactionstatus ADD VALUE IF NOT EXISTS 'FAILED'")

    # recovery_actions: execution_mode, verified_at
    ra_cols = [c["name"] for c in inspector.get_columns("recovery_actions")]
    if "execution_mode" not in ra_cols:
        op.add_column("recovery_actions", sa.Column("execution_mode", sa.String(length=30), nullable=True))
    if "verified_at" not in ra_cols:
        op.add_column("recovery_actions", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))

    # payment_events: nullable payment_id, processed_at, processing_result
    pe_cols = [c["name"] for c in inspector.get_columns("payment_events")]
    with op.batch_alter_table("payment_events") as batch_op:
        batch_op.alter_column("payment_id", existing_type=sa.Integer(), nullable=True)
        if "processed_at" not in pe_cols:
            batch_op.add_column(sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True))
        if "processing_result" not in pe_cols:
            batch_op.add_column(sa.Column("processing_result", sa.Text(), nullable=True))

    # communications: delivery_status, execution_mode
    comm_cols = [c["name"] for c in inspector.get_columns("communications")]
    if "delivery_status" not in comm_cols:
        op.add_column("communications", sa.Column("delivery_status", sa.String(length=50), nullable=True))
    if "execution_mode" not in comm_cols:
        op.add_column("communications", sa.Column("execution_mode", sa.String(length=30), nullable=True))

    # recovery_ledger: unique constraints on case_id and payment_id
    rl_uniques = [u["name"] for u in inspector.get_unique_constraints("recovery_ledger")]
    with op.batch_alter_table("recovery_ledger") as batch_op:
        if "uq_recovery_ledger_case_id" not in rl_uniques:
            batch_op.create_unique_constraint("uq_recovery_ledger_case_id", ["case_id"])
        if "uq_recovery_ledger_payment_id" not in rl_uniques:
            batch_op.create_unique_constraint("uq_recovery_ledger_payment_id", ["payment_id"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    rl_uniques = [u["name"] for u in inspector.get_unique_constraints("recovery_ledger")]
    with op.batch_alter_table("recovery_ledger") as batch_op:
        if "uq_recovery_ledger_payment_id" in rl_uniques:
            batch_op.drop_constraint("uq_recovery_ledger_payment_id", type_="unique")
        if "uq_recovery_ledger_case_id" in rl_uniques:
            batch_op.drop_constraint("uq_recovery_ledger_case_id", type_="unique")

    comm_cols = [c["name"] for c in inspector.get_columns("communications")]
    with op.batch_alter_table("communications") as batch_op:
        if "execution_mode" in comm_cols:
            batch_op.drop_column("execution_mode")
        if "delivery_status" in comm_cols:
            batch_op.drop_column("delivery_status")

    pe_cols = [c["name"] for c in inspector.get_columns("payment_events")]
    with op.batch_alter_table("payment_events") as batch_op:
        if "processing_result" in pe_cols:
            batch_op.drop_column("processing_result")
        if "processed_at" in pe_cols:
            batch_op.drop_column("processed_at")

    ra_cols = [c["name"] for c in inspector.get_columns("recovery_actions")]
    with op.batch_alter_table("recovery_actions") as batch_op:
        if "verified_at" in ra_cols:
            batch_op.drop_column("verified_at")
        if "execution_mode" in ra_cols:
            batch_op.drop_column("execution_mode")
