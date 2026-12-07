"""add optional description column to machines

Revision ID: 0002_add_machine_description
Revises: 0001_initial_schema
Create Date: 2026-12-07 14:45:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_add_machine_description"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("machines", sa.Column("description", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("machines", "description")
