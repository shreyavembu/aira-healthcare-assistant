"""email verification: users.email_verified_at and email_otps

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-23

Existing accounts are NOT marked verified in bulk. Only the trusted demo accounts created by
scripts/seed_demo.py (listed explicitly below) are grandfathered as email-verified. Every other
existing account stays unverified and is asked for a 6-digit code the next time it logs in.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# The fixed, known demo accounts from scripts/seed_demo.py. Deliberately an explicit list, not a pattern.
TRUSTED_DEMO_EMAILS = (
    "admin@aira.demo",
    "doctor@aira.demo",
    "priya@aira.demo",
    "arjun@aira.demo",
    "rahul@aira.demo",
    "ananya@aira.demo",
)


def upgrade() -> None:
    op.add_column('users', sa.Column('email_verified_at', sa.DateTime(timezone=True), nullable=True))
    op.create_table('email_otps',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('purpose', sa.String(length=30), nullable=False),
        sa.Column('code_hash', sa.String(length=64), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('consumed_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_email_otps_user_id'), 'email_otps', ['user_id'], unique=False)

    users = sa.table('users', sa.column('email', sa.String), sa.column('created_at', sa.DateTime(timezone=True)),
                     sa.column('email_verified_at', sa.DateTime(timezone=True)))
    op.execute(
        users.update()
        .where(sa.func.lower(users.c.email).in_(TRUSTED_DEMO_EMAILS))
        .values(email_verified_at=users.c.created_at)
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_email_otps_user_id'), table_name='email_otps')
    op.drop_table('email_otps')
    with op.batch_alter_table('users') as batch:  # batch mode so the downgrade also works on SQLite
        batch.drop_column('email_verified_at')
