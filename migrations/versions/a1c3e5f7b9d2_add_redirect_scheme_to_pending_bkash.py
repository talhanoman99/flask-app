"""add redirect_scheme to pending_bkash

Revision ID: a1c3e5f7b9d2
Revises: db82f71b3be6
Create Date: 2026-02-24

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'a1c3e5f7b9d2'
down_revision = 'db82f71b3be6'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'pending_bkash_payments',
        sa.Column('redirect_scheme', sa.String(50), nullable=True)
    )


def downgrade():
    op.drop_column('pending_bkash_payments', 'redirect_scheme')
