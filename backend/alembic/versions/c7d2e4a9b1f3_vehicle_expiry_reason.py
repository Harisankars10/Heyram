"""add vehicle expired_at and status_reason

Revision ID: c7d2e4a9b1f3
Revises: b4c8e91f2a70
Create Date: 2026-12-12
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c7d2e4a9b1f3"
down_revision: Union[str, Sequence[str], None] = "b4c8e91f2a70"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("vehicles", sa.Column("expired_at", sa.DateTime(), nullable=True))
    op.add_column("vehicles", sa.Column("status_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("vehicles", "status_reason")
    op.drop_column("vehicles", "expired_at")
