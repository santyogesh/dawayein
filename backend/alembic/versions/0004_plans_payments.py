"""yearly plans, payments, pharmacy theme

Revision ID: 0004
Revises: 0003
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _repair_early_preview_db(insp) -> None:
    """An early preview of this branch shipped a different migration also numbered 0003 (plans/payments).
    A database stamped by it skipped the real 0003 (FSDA rules v2). Detect that, apply the real 0003,
    and let the steps below skip what already exists."""
    cols = {c["name"] for c in insp.get_columns("pharmacists")}
    if "registration_valid_until" in cols:
        return
    import importlib.util
    import os
    path = os.path.join(os.path.dirname(__file__), "0003_fsda_rules_v2.py")
    spec = importlib.util.spec_from_file_location("_dw_0003", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.upgrade()


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    _repair_early_preview_db(insp)
    tables = set(insp.get_table_names())
    if "platform_settings" in tables:  # left by the same early preview; unused
        op.drop_table("platform_settings")
    if "theme" not in {c["name"] for c in insp.get_columns("pharmacies")}:
        op.add_column("pharmacies", sa.Column("theme", sa.JSON(), nullable=True))
    if "payments" in tables:
        op.execute("UPDATE subscriptions SET plan = 'base' WHERE plan IN ('monthly', 'annual')")
        return
    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan", sa.String(20), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("provider_order_id", sa.String(120)),
        sa.Column("provider_payment_id", sa.String(120)),
        sa.Column("payer_note", sa.Text()),
        sa.Column("admin_note", sa.Text()),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("reviewed_by", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        sa.Column("period_start", sa.Date()),
        sa.Column("period_end", sa.Date()),
        sa.Column("raw", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider", "provider_order_id"),
    )
    op.create_index("ix_payments_tenant_id", "payments", ["tenant_id"])
    op.create_index("ix_payments_status", "payments", ["status"])
    # Old placeholder plan names -> the new yearly plans.
    op.execute("UPDATE subscriptions SET plan = 'base' WHERE plan IN ('monthly', 'annual')")


def downgrade() -> None:
    op.drop_index("ix_payments_status", "payments")
    op.drop_index("ix_payments_tenant_id", "payments")
    op.drop_table("payments")
    op.drop_column("pharmacies", "theme")
