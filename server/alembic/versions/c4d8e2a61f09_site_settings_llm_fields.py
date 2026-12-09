"""site settings llm fields

Revision ID: c4d8e2a61f09
Revises: 7a3c9f2e1b04
Create Date: 2026-12-09 10:40:00.000000

0.13.0：问一问引擎配置下沉 SiteSettings 单例（主用供应商/主备模型/自动拉最新），
key 不落库仍走 .env；既有行经 server_default 自动获得默认值（默认主用 MiniMax、DeepSeek 为备）。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4d8e2a61f09'
down_revision: Union[str, Sequence[str], None] = '7a3c9f2e1b04'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('site_settings', sa.Column(
        'llm_provider', sa.String(length=16), server_default='minimax', nullable=False))
    op.add_column('site_settings', sa.Column(
        'llm_primary_model', sa.String(length=64), server_default='', nullable=False))
    op.add_column('site_settings', sa.Column(
        'llm_backup_model', sa.String(length=64), server_default='', nullable=False))
    op.add_column('site_settings', sa.Column(
        'llm_auto_refresh', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_check_constraint(
        'ck_site_settings_llm_provider',
        'site_settings',
        "llm_provider IN ('minimax', 'deepseek', 'rule')",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_site_settings_llm_provider', 'site_settings', type_='check')
    op.drop_column('site_settings', 'llm_auto_refresh')
    op.drop_column('site_settings', 'llm_backup_model')
    op.drop_column('site_settings', 'llm_primary_model')
    op.drop_column('site_settings', 'llm_provider')
