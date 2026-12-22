"""Rename known legacy default site brands to 仓笑

Revision ID: a1b2c3d4e5f6
Revises: e6f7a8b9c0d1
Create Date: 2026-12-21 16:20:00

Only known legacy default names are changed; custom site names and all other
settings are preserved. This forward data migration intentionally has no
reverse rename, which could overwrite a name chosen after the upgrade.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "e6f7a8b9c0d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE site_settings SET name='仓笑' WHERE name IN ('昨日仓', '青山回收站')")


def downgrade() -> None:
    # Data-only rename is intentionally irreversible; schema remains compatible.
    pass
