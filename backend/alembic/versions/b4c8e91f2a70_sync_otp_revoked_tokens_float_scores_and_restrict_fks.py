"""sync_otp_revoked_tokens_float_scores_and_restrict_fks

Revision ID: b4c8e91f2a70
Revises: a2eab18b1c63
Create Date: 2026-12-12 01:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b4c8e91f2a70'
down_revision: Union[str, Sequence[str], None] = 'a2eab18b1c63'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _replace_fk_ondelete(table_name: str, column_name: str, ref_table: str, ondelete: str) -> None:
    """Portably replace a foreign key constraint across SQLite (batch) and PostgreSQL."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    fk_name = None
    for fk in inspector.get_foreign_keys(table_name):
        if fk.get("constrained_columns") == [column_name] and fk.get("referred_table") == ref_table:
            fk_name = fk.get("name")
            break

    with op.batch_alter_table(table_name, schema=None) as batch_op:
        if fk_name:
            batch_op.drop_constraint(fk_name, type_='foreignkey')
        batch_op.create_foreign_key(
            f"fk_{table_name}_{column_name}_{ref_table}",
            ref_table,
            [column_name],
            ['id'],
            ondelete=ondelete,
        )


def upgrade() -> None:
    """Add OTP & revoked token tables, use Float scores, and enforce RESTRICT on financial/listing FKs."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if 'otp_verifications' not in existing_tables:
        op.create_table(
            'otp_verifications',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('otp_code', sa.String(length=6), nullable=False),
            sa.Column('otp_type', sa.String(length=20), nullable=False),
            sa.Column('is_verified', sa.Boolean(), nullable=False),
            sa.Column('is_expired', sa.Boolean(), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('expires_at', sa.DateTime(), nullable=False),
            sa.Column('verified_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        with op.batch_alter_table('otp_verifications', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_otp_verifications_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_otp_verifications_user_id'), ['user_id'], unique=False)

    if 'revoked_tokens' not in existing_tables:
        op.create_table(
            'revoked_tokens',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('jti', sa.String(length=64), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=True),
            sa.Column('token_type', sa.String(length=30), nullable=False),
            sa.Column('revoked_at', sa.DateTime(), nullable=False),
            sa.Column('expires_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id'),
        )
        with op.batch_alter_table('revoked_tokens', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_revoked_tokens_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_revoked_tokens_jti'), ['jti'], unique=True)
            batch_op.create_index(batch_op.f('ix_revoked_tokens_user_id'), ['user_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_revoked_tokens_expires_at'), ['expires_at'], unique=False)

    with op.batch_alter_table('document_verifications', schema=None) as batch_op:
        batch_op.alter_column('confidence_score', existing_type=sa.Integer(), type_=sa.Float(), existing_nullable=True)

    with op.batch_alter_table('vehicle_condition_reports', schema=None) as batch_op:
        batch_op.alter_column('condition_score', existing_type=sa.Integer(), type_=sa.Float(), existing_nullable=True)

    with op.batch_alter_table('price_recommendations', schema=None) as batch_op:
        batch_op.alter_column('confidence_score', existing_type=sa.Integer(), type_=sa.Float(), existing_nullable=True)

    _replace_fk_ondelete('vehicles', 'seller_id', 'seller_profiles', 'RESTRICT')
    _replace_fk_ondelete('sold_vehicles', 'vehicle_id', 'vehicles', 'RESTRICT')
    _replace_fk_ondelete('sold_vehicles', 'seller_id', 'seller_profiles', 'RESTRICT')
    _replace_fk_ondelete('refunds', 'sold_vehicle_id', 'sold_vehicles', 'RESTRICT')
    _replace_fk_ondelete('refunds', 'seller_id', 'seller_profiles', 'RESTRICT')


def downgrade() -> None:
    """Revert sync changes."""
    _replace_fk_ondelete('refunds', 'seller_id', 'seller_profiles', 'CASCADE')
    _replace_fk_ondelete('refunds', 'sold_vehicle_id', 'sold_vehicles', 'CASCADE')
    _replace_fk_ondelete('sold_vehicles', 'seller_id', 'seller_profiles', 'CASCADE')
    _replace_fk_ondelete('sold_vehicles', 'vehicle_id', 'vehicles', 'CASCADE')
    _replace_fk_ondelete('vehicles', 'seller_id', 'seller_profiles', 'CASCADE')

    with op.batch_alter_table('price_recommendations', schema=None) as batch_op:
        batch_op.alter_column('confidence_score', existing_type=sa.Float(), type_=sa.Integer(), existing_nullable=True)

    with op.batch_alter_table('vehicle_condition_reports', schema=None) as batch_op:
        batch_op.alter_column('condition_score', existing_type=sa.Float(), type_=sa.Integer(), existing_nullable=True)

    with op.batch_alter_table('document_verifications', schema=None) as batch_op:
        batch_op.alter_column('confidence_score', existing_type=sa.Float(), type_=sa.Integer(), existing_nullable=True)

    op.drop_table('revoked_tokens')
    op.drop_table('otp_verifications')

