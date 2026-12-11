"""FSDA rules v2: pharmacist registration validity, regulatory config with sources and price switch

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-11

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('pharmacists', sa.Column('registration_valid_until', sa.Date(), nullable=True))

    # If a regulatory config already exists, add a new version that keeps admin edits, fills new keys,
    # and replaces the source notes and price rules with the Dec 2026 research. Prices start hidden.
    from app.regulatory import DEFAULT_UP_CONFIG, merged_with_defaults

    conn = op.get_bind()
    t = sa.table('regulatory_configs', sa.column('id', sa.Uuid), sa.column('region', sa.String),
                 sa.column('version', sa.Integer), sa.column('config', sa.JSON), sa.column('change_note', sa.Text),
                 sa.column('created_at', sa.DateTime(timezone=True)))
    row = conn.execute(sa.select(t.c.version, t.c.config).where(t.c.region == 'UP')
                       .order_by(t.c.version.desc()).limit(1)).first()
    if row is None:
        return
    cfg = merged_with_defaults(dict(row.config))
    for k in ("source", "price_transparency", "rules"):
        cfg[k] = DEFAULT_UP_CONFIG[k]
    # fields whose classification changed with the new research take the new value
    for f in ("pharmacy_council", "qualification"):
        cfg["pharmacist_fields"][f] = DEFAULT_UP_CONFIG["pharmacist_fields"][f]
    cfg["public_prices_enabled"] = False
    import uuid
    from datetime import datetime, timezone
    conn.execute(t.insert().values(id=uuid.uuid4(), region='UP', version=row.version + 1, config=cfg,
                                   created_at=datetime.now(timezone.utc),
                                   change_note='FSDA rules v2: sources, licence/pharmacist validity, PTR/PTC for '
                                               'hospital pharmacies, public prices switched off'))


def downgrade() -> None:
    op.drop_column('pharmacists', 'registration_valid_until')
