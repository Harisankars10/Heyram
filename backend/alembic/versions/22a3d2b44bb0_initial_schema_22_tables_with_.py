"""Initial schema - 22 tables with relationships and constraints

Revision ID: 22a3d2b44bb0
Revises: 
Create Date: 2026-12-08 16:05:01.754283

This migration creates all 22 database tables for the Car Marketplace backend:
- User authentication and profiles (users, seller_profiles, buyer_profiles)
- Vehicle listings (vehicles)
- Document management (vehicle_images, vehicle_documents, document_verification)
- Financial tracking (seller_advances, monthly_charges, seller_balances)
- Payment processing (payment_transactions)
- Buyer features (buyer_subscriptions, unlocked_contacts, saved_vehicles, vehicle_comparisons)
- Sales management (sold_vehicles, refunds)
- AI features (vehicle_condition_reports, price_recommendations)
- System features (notifications, audit_logs)
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '22a3d2b44bb0'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Create all tables with proper relationships and constraints.
    
    Table Creation Order (respects foreign key dependencies):
    1. users (no dependencies)
    2. seller_profiles, buyer_profiles (depend on users)
    3. vehicles (depend on seller_profiles)
    4. All other tables (depend on users, vehicles, etc.)
    """
    
    # ===== ENUMS =====
    # Create all enum types first
    
    user_role_enum = postgresql.ENUM('BUYER', 'SELLER', 'ADMIN', name='userrole', create_type=True)
    user_role_enum.create(op.get_bind(), checkfirst=True)
    
    verification_status_enum = postgresql.ENUM('PENDING', 'VERIFIED', 'REJECTED', name='verificationstatus', create_type=True)
    verification_status_enum.create(op.get_bind(), checkfirst=True)
    
    listing_status_enum = postgresql.ENUM('DRAFT', 'PENDING_APPROVAL', 'ACTIVE', 'SOLD', 'INACTIVE', 'REJECTED', name='listingstatus', create_type=True)
    listing_status_enum.create(op.get_bind(), checkfirst=True)
    
    fuel_type_enum = postgresql.ENUM('PETROL', 'DIESEL', 'CNG', 'ELECTRIC', 'HYBRID', name='fueltype', create_type=True)
    fuel_type_enum.create(op.get_bind(), checkfirst=True)
    
    transmission_type_enum = postgresql.ENUM('MANUAL', 'AUTOMATIC', 'SEMI_AUTOMATIC', name='transmissiontype', create_type=True)
    transmission_type_enum.create(op.get_bind(), checkfirst=True)
    
    condition_rating_enum = postgresql.ENUM('EXCELLENT', 'GOOD', 'FAIR', 'POOR', name='conditionrating', create_type=True)
    condition_rating_enum.create(op.get_bind(), checkfirst=True)
    
    document_type_enum = postgresql.ENUM('RC', 'INSURANCE', 'PUC', 'SERVICE_HISTORY', 'NOC', 'OTHER', name='documenttype', create_type=True)
    document_type_enum.create(op.get_bind(), checkfirst=True)
    
    document_verification_status_enum = postgresql.ENUM('PENDING', 'VERIFIED', 'REJECTED', name='documentverificationstatus', create_type=True)
    document_verification_status_enum.create(op.get_bind(), checkfirst=True)
    
    payment_status_enum = postgresql.ENUM('PENDING', 'COMPLETED', 'FAILED', 'REFUNDED', name='paymentstatus', create_type=True)
    payment_status_enum.create(op.get_bind(), checkfirst=True)
    
    transaction_type_enum = postgresql.ENUM('SELLER_ADVANCE', 'MONTHLY_CHARGE', 'BUYER_SUBSCRIPTION', 'REFUND', name='transactiontype', create_type=True)
    transaction_type_enum.create(op.get_bind(), checkfirst=True)
    
    payment_method_enum = postgresql.ENUM('CARD', 'UPI', 'NET_BANKING', 'WALLET', 'EMI', name='paymentmethod', create_type=True)
    payment_method_enum.create(op.get_bind(), checkfirst=True)
    
    transaction_status_enum = postgresql.ENUM('PENDING', 'AUTHORIZED', 'CAPTURED', 'COMPLETED', 'FAILED', 'REFUNDED', 'CANCELLED', name='transactionstatus', create_type=True)
    transaction_status_enum.create(op.get_bind(), checkfirst=True)
    
    refund_status_enum = postgresql.ENUM('PENDING', 'APPROVED', 'REJECTED', 'PROCESSED', name='refundstatus', create_type=True)
    refund_status_enum.create(op.get_bind(), checkfirst=True)
    
    notification_type_enum = postgresql.ENUM(
        'LISTING_APPROVED', 'LISTING_REJECTED', 'VEHICLE_SOLD', 'MONTHLY_CHARGE',
        'REFUND_PROCESSED', 'SUBSCRIPTION_EXPIRING', 'NEW_MESSAGE', 'SYSTEM_ALERT',
        name='notificationtype', create_type=True
    )
    notification_type_enum.create(op.get_bind(), checkfirst=True)
    
    # ===== TABLE 1: USERS =====
    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('username', sa.String(length=100), nullable=True),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('role', user_role_enum, nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('is_verified', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('last_login_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email'),
        sa.UniqueConstraint('username')
    )
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    op.create_index(op.f('ix_users_id'), 'users', ['id'], unique=False)
    op.create_index(op.f('ix_users_is_active'), 'users', ['is_active'], unique=False)
    op.create_index(op.f('ix_users_role'), 'users', ['role'], unique=False)
    op.create_index(op.f('ix_users_username'), 'users', ['username'], unique=True)
    
    # ===== TABLE 2: SELLER_PROFILES =====
    op.create_table(
        'seller_profiles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('full_name', sa.String(length=255), nullable=False),
        sa.Column('phone', sa.String(length=20), nullable=False),
        sa.Column('address', sa.String(length=500), nullable=True),
        sa.Column('city', sa.String(length=100), nullable=False),
        sa.Column('state', sa.String(length=100), nullable=False),
        sa.Column('pincode', sa.String(length=10), nullable=True),
        sa.Column('verification_status', verification_status_enum, nullable=False, server_default='PENDING'),
        sa.Column('verified_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id')
    )
    op.create_index(op.f('ix_seller_profiles_id'), 'seller_profiles', ['id'], unique=False)
    op.create_index(op.f('ix_seller_profiles_user_id'), 'seller_profiles', ['user_id'], unique=True)
    op.create_index(op.f('ix_seller_profiles_verification_status'), 'seller_profiles', ['verification_status'], unique=False)
    
    # ===== TABLE 3: BUYER_PROFILES =====
    op.create_table(
        'buyer_profiles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('full_name', sa.String(length=255), nullable=False),
        sa.Column('phone', sa.String(length=20), nullable=True),
        sa.Column('preferred_brands', sa.Text(), nullable=True),
        sa.Column('budget_min', sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column('budget_max', sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column('preferred_fuel_type', sa.String(length=50), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id')
    )
    op.create_index(op.f('ix_buyer_profiles_id'), 'buyer_profiles', ['id'], unique=False)
    op.create_index(op.f('ix_buyer_profiles_user_id'), 'buyer_profiles', ['user_id'], unique=True)
    
    # ===== TABLE 4: VEHICLES =====
    op.create_table(
        'vehicles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('seller_id', sa.Integer(), nullable=False),
        sa.Column('brand', sa.String(length=100), nullable=False),
        sa.Column('model', sa.String(length=100), nullable=False),
        sa.Column('year', sa.Integer(), nullable=False),
        sa.Column('km_driven', sa.Integer(), nullable=False),
        sa.Column('fuel_type', fuel_type_enum, nullable=False),
        sa.Column('transmission', transmission_type_enum, nullable=False),
        sa.Column('owners_count', sa.Integer(), nullable=False),
        sa.Column('price', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('city', sa.String(length=100), nullable=False),
        sa.Column('state', sa.String(length=100), nullable=False),
        sa.Column('listing_status', listing_status_enum, nullable=False, server_default='DRAFT'),
        sa.Column('views_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('condition_rating', condition_rating_enum, nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('approved_at', sa.DateTime(), nullable=True),
        sa.Column('sold_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['seller_id'], ['seller_profiles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_vehicles_brand'), 'vehicles', ['brand'], unique=False)
    op.create_index(op.f('ix_vehicles_city'), 'vehicles', ['city'], unique=False)
    op.create_index(op.f('ix_vehicles_fuel_type'), 'vehicles', ['fuel_type'], unique=False)
    op.create_index(op.f('ix_vehicles_id'), 'vehicles', ['id'], unique=False)
    op.create_index(op.f('ix_vehicles_listing_status'), 'vehicles', ['listing_status'], unique=False)
    op.create_index(op.f('ix_vehicles_price'), 'vehicles', ['price'], unique=False)
    op.create_index(op.f('ix_vehicles_seller_id'), 'vehicles', ['seller_id'], unique=False)
    op.create_index(op.f('ix_vehicles_year'), 'vehicles', ['year'], unique=False)
    
    # ===== TABLE 5: VEHICLE_IMAGES =====
    op.create_table(
        'vehicle_images',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('vehicle_id', sa.Integer(), nullable=False),
        sa.Column('image_url', sa.String(length=500), nullable=False),
        sa.Column('display_order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('is_primary', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('uploaded_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['vehicle_id'], ['vehicles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_vehicle_images_id'), 'vehicle_images', ['id'], unique=False)
    op.create_index(op.f('ix_vehicle_images_vehicle_id'), 'vehicle_images', ['vehicle_id'], unique=False)
    
    # ===== TABLE 6: VEHICLE_DOCUMENTS =====
    op.create_table(
        'vehicle_documents',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('vehicle_id', sa.Integer(), nullable=False),
        sa.Column('document_type', document_type_enum, nullable=False),
        sa.Column('document_url', sa.String(length=500), nullable=False),
        sa.Column('uploaded_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['vehicle_id'], ['vehicles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_vehicle_documents_id'), 'vehicle_documents', ['id'], unique=False)
    op.create_index(op.f('ix_vehicle_documents_vehicle_id'), 'vehicle_documents', ['vehicle_id'], unique=False)
    
    # ===== TABLE 7: DOCUMENT_VERIFICATION =====
    op.create_table(
        'document_verification',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('document_id', sa.Integer(), nullable=False),
        sa.Column('verified_by', sa.Integer(), nullable=True),
        sa.Column('status', document_verification_status_enum, nullable=False, server_default='PENDING'),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('verified_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['document_id'], ['vehicle_documents.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['verified_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('document_id')
    )
    op.create_index(op.f('ix_document_verification_document_id'), 'document_verification', ['document_id'], unique=True)
    op.create_index(op.f('ix_document_verification_id'), 'document_verification', ['id'], unique=False)
    
    # ===== TABLE 8: SELLER_ADVANCES =====
    op.create_table(
        'seller_advances',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('seller_id', sa.Integer(), nullable=False),
        sa.Column('vehicle_id', sa.Integer(), nullable=False),
        sa.Column('advance_amount', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('advance_percentage', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('payment_status', payment_status_enum, nullable=False, server_default='PENDING'),
        sa.Column('paid_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['seller_id'], ['seller_profiles.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['vehicle_id'], ['vehicles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('vehicle_id')
    )
    op.create_index(op.f('ix_seller_advances_id'), 'seller_advances', ['id'], unique=False)
    op.create_index(op.f('ix_seller_advances_seller_id'), 'seller_advances', ['seller_id'], unique=False)
    op.create_index(op.f('ix_seller_advances_vehicle_id'), 'seller_advances', ['vehicle_id'], unique=True)
    
    # ===== TABLE 9: MONTHLY_CHARGES =====
    op.create_table(
        'monthly_charges',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('vehicle_id', sa.Integer(), nullable=False),
        sa.Column('charge_amount', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('charge_month', sa.Integer(), nullable=False),
        sa.Column('charge_year', sa.Integer(), nullable=False),
        sa.Column('payment_status', payment_status_enum, nullable=False, server_default='PENDING'),
        sa.Column('due_date', sa.DateTime(), nullable=False),
        sa.Column('paid_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['vehicle_id'], ['vehicles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('vehicle_id', 'charge_month', 'charge_year', name='uq_monthly_charge_vehicle_month_year')
    )
    op.create_index(op.f('ix_monthly_charges_id'), 'monthly_charges', ['id'], unique=False)
    op.create_index(op.f('ix_monthly_charges_vehicle_id'), 'monthly_charges', ['vehicle_id'], unique=False)
    
    # ===== TABLE 10: SELLER_BALANCES =====
    op.create_table(
        'seller_balances',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('seller_id', sa.Integer(), nullable=False),
        sa.Column('vehicle_id', sa.Integer(), nullable=False),
        sa.Column('initial_advance', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('total_deductions', sa.Numeric(precision=12, scale=2), nullable=False, server_default='0.00'),
        sa.Column('remaining_balance', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['seller_id'], ['seller_profiles.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['vehicle_id'], ['vehicles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('vehicle_id')
    )
    op.create_index(op.f('ix_seller_balances_id'), 'seller_balances', ['id'], unique=False)
    op.create_index(op.f('ix_seller_balances_seller_id'), 'seller_balances', ['seller_id'], unique=False)
    op.create_index(op.f('ix_seller_balances_vehicle_id'), 'seller_balances', ['vehicle_id'], unique=True)
    
    # ===== TABLE 11: PAYMENT_TRANSACTIONS =====
    op.create_table(
        'payment_transactions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('transaction_type', transaction_type_enum, nullable=False),
        sa.Column('amount', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False, server_default='INR'),
        sa.Column('payment_gateway', sa.String(length=50), nullable=False, server_default='RAZORPAY'),
        sa.Column('gateway_order_id', sa.String(length=255), nullable=True),
        sa.Column('gateway_payment_id', sa.String(length=255), nullable=True),
        sa.Column('gateway_signature', sa.String(length=500), nullable=True),
        sa.Column('payment_status', transaction_status_enum, nullable=False, server_default='PENDING'),
        sa.Column('payment_method', payment_method_enum, nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('payment_metadata', sa.Text(), nullable=True),
        sa.Column('failure_reason', sa.Text(), nullable=True),
        sa.Column('paid_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_payment_transactions_gateway_order_id'), 'payment_transactions', ['gateway_order_id'], unique=True)
    op.create_index(op.f('ix_payment_transactions_gateway_payment_id'), 'payment_transactions', ['gateway_payment_id'], unique=True)
    op.create_index(op.f('ix_payment_transactions_id'), 'payment_transactions', ['id'], unique=False)
    op.create_index(op.f('ix_payment_transactions_payment_status'), 'payment_transactions', ['payment_status'], unique=False)
    op.create_index(op.f('ix_payment_transactions_transaction_type'), 'payment_transactions', ['transaction_type'], unique=False)
    op.create_index(op.f('ix_payment_transactions_user_id'), 'payment_transactions', ['user_id'], unique=False)
    
    # ===== TABLE 12: BUYER_SUBSCRIPTIONS =====
    op.create_table(
        'buyer_subscriptions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('buyer_id', sa.Integer(), nullable=False),
        sa.Column('subscription_amount', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('max_contacts', sa.Integer(), nullable=False),
        sa.Column('contacts_used', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('subscription_start', sa.DateTime(), nullable=False),
        sa.Column('subscription_end', sa.DateTime(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['buyer_id'], ['buyer_profiles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_buyer_subscriptions_buyer_id'), 'buyer_subscriptions', ['buyer_id'], unique=False)
    op.create_index(op.f('ix_buyer_subscriptions_id'), 'buyer_subscriptions', ['id'], unique=False)
    op.create_index(op.f('ix_buyer_subscriptions_is_active'), 'buyer_subscriptions', ['is_active'], unique=False)
    
    # ===== TABLE 13: UNLOCKED_CONTACTS =====
    op.create_table(
        'unlocked_contacts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('buyer_subscription_id', sa.Integer(), nullable=False),
        sa.Column('vehicle_id', sa.Integer(), nullable=False),
        sa.Column('seller_id', sa.Integer(), nullable=False),
        sa.Column('unlocked_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['buyer_subscription_id'], ['buyer_subscriptions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['seller_id'], ['seller_profiles.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['vehicle_id'], ['vehicles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('buyer_subscription_id', 'vehicle_id', name='uq_unlocked_contact_subscription_vehicle')
    )
    op.create_index(op.f('ix_unlocked_contacts_buyer_subscription_id'), 'unlocked_contacts', ['buyer_subscription_id'], unique=False)
    op.create_index(op.f('ix_unlocked_contacts_id'), 'unlocked_contacts', ['id'], unique=False)
    op.create_index(op.f('ix_unlocked_contacts_vehicle_id'), 'unlocked_contacts', ['vehicle_id'], unique=False)
    
    # ===== TABLE 14: SAVED_VEHICLES =====
    op.create_table(
        'saved_vehicles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('buyer_id', sa.Integer(), nullable=False),
        sa.Column('vehicle_id', sa.Integer(), nullable=False),
        sa.Column('saved_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['buyer_id'], ['buyer_profiles.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['vehicle_id'], ['vehicles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('buyer_id', 'vehicle_id', name='uq_saved_vehicle_buyer_vehicle')
    )
    op.create_index(op.f('ix_saved_vehicles_buyer_id'), 'saved_vehicles', ['buyer_id'], unique=False)
    op.create_index(op.f('ix_saved_vehicles_id'), 'saved_vehicles', ['id'], unique=False)
    op.create_index(op.f('ix_saved_vehicles_vehicle_id'), 'saved_vehicles', ['vehicle_id'], unique=False)
    
    # ===== TABLE 15: VEHICLE_COMPARISONS =====
    op.create_table(
        'vehicle_comparisons',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('buyer_id', sa.Integer(), nullable=False),
        sa.Column('vehicle_ids', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['buyer_id'], ['buyer_profiles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_vehicle_comparisons_buyer_id'), 'vehicle_comparisons', ['buyer_id'], unique=False)
    op.create_index(op.f('ix_vehicle_comparisons_id'), 'vehicle_comparisons', ['id'], unique=False)
    
    # ===== TABLE 16: SOLD_VEHICLES =====
    op.create_table(
        'sold_vehicles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('vehicle_id', sa.Integer(), nullable=False),
        sa.Column('sold_price', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('sold_date', sa.DateTime(), nullable=False),
        sa.Column('buyer_name', sa.String(length=255), nullable=True),
        sa.Column('buyer_contact', sa.String(length=15), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['vehicle_id'], ['vehicles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('vehicle_id')
    )
    op.create_index(op.f('ix_sold_vehicles_id'), 'sold_vehicles', ['id'], unique=False)
    op.create_index(op.f('ix_sold_vehicles_vehicle_id'), 'sold_vehicles', ['vehicle_id'], unique=True)
    
    # ===== TABLE 17: REFUNDS =====
    op.create_table(
        'refunds',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('sold_vehicle_id', sa.Integer(), nullable=False),
        sa.Column('seller_id', sa.Integer(), nullable=False),
        sa.Column('refund_amount', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('refund_status', refund_status_enum, nullable=False, server_default='PENDING'),
        sa.Column('approved_by', sa.Integer(), nullable=True),
        sa.Column('approved_at', sa.DateTime(), nullable=True),
        sa.Column('processed_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['approved_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['seller_id'], ['seller_profiles.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['sold_vehicle_id'], ['sold_vehicles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('sold_vehicle_id')
    )
    op.create_index(op.f('ix_refunds_id'), 'refunds', ['id'], unique=False)
    op.create_index(op.f('ix_refunds_seller_id'), 'refunds', ['seller_id'], unique=False)
    op.create_index(op.f('ix_refunds_sold_vehicle_id'), 'refunds', ['sold_vehicle_id'], unique=True)
    
    # ===== TABLE 18: VEHICLE_CONDITION_REPORTS =====
    op.create_table(
        'vehicle_condition_reports',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('vehicle_id', sa.Integer(), nullable=False),
        sa.Column('overall_score', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('exterior_score', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('interior_score', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('engine_score', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('report_data', sa.Text(), nullable=False),
        sa.Column('generated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['vehicle_id'], ['vehicles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('vehicle_id')
    )
    op.create_index(op.f('ix_vehicle_condition_reports_id'), 'vehicle_condition_reports', ['id'], unique=False)
    op.create_index(op.f('ix_vehicle_condition_reports_vehicle_id'), 'vehicle_condition_reports', ['vehicle_id'], unique=True)
    
    # ===== TABLE 19: PRICE_RECOMMENDATIONS =====
    op.create_table(
        'price_recommendations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('vehicle_id', sa.Integer(), nullable=False),
        sa.Column('recommended_price', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('min_price', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('max_price', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('confidence_score', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('factors', sa.Text(), nullable=False),
        sa.Column('generated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['vehicle_id'], ['vehicles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('vehicle_id')
    )
    op.create_index(op.f('ix_price_recommendations_id'), 'price_recommendations', ['id'], unique=False)
    op.create_index(op.f('ix_price_recommendations_vehicle_id'), 'price_recommendations', ['vehicle_id'], unique=True)
    
    # ===== TABLE 20: NOTIFICATIONS =====
    op.create_table(
        'notifications',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('notification_type', notification_type_enum, nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('is_read', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('notification_metadata', sa.Text(), nullable=True),
        sa.Column('sent_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('read_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_notifications_id'), 'notifications', ['id'], unique=False)
    op.create_index(op.f('ix_notifications_is_read'), 'notifications', ['is_read'], unique=False)
    op.create_index(op.f('ix_notifications_notification_type'), 'notifications', ['notification_type'], unique=False)
    op.create_index(op.f('ix_notifications_user_id'), 'notifications', ['user_id'], unique=False)
    
    # ===== TABLE 21: AUDIT_LOGS =====
    op.create_table(
        'audit_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=100), nullable=False),
        sa.Column('entity_type', sa.String(length=50), nullable=True),
        sa.Column('entity_id', sa.Integer(), nullable=True),
        sa.Column('old_value', sa.Text(), nullable=True),
        sa.Column('new_value', sa.Text(), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.String(length=500), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_audit_logs_action'), 'audit_logs', ['action'], unique=False)
    op.create_index(op.f('ix_audit_logs_created_at'), 'audit_logs', ['created_at'], unique=False)
    op.create_index(op.f('ix_audit_logs_entity_id'), 'audit_logs', ['entity_id'], unique=False)
    op.create_index(op.f('ix_audit_logs_entity_type'), 'audit_logs', ['entity_type'], unique=False)
    op.create_index(op.f('ix_audit_logs_id'), 'audit_logs', ['id'], unique=False)
    op.create_index(op.f('ix_audit_logs_user_id'), 'audit_logs', ['user_id'], unique=False)


def downgrade() -> None:
    """
    Drop all tables in reverse order of creation.
    """
    # Drop tables (reverse order)
    op.drop_table('audit_logs')
    op.drop_table('notifications')
    op.drop_table('price_recommendations')
    op.drop_table('vehicle_condition_reports')
    op.drop_table('refunds')
    op.drop_table('sold_vehicles')
    op.drop_table('vehicle_comparisons')
    op.drop_table('saved_vehicles')
    op.drop_table('unlocked_contacts')
    op.drop_table('buyer_subscriptions')
    op.drop_table('payment_transactions')
    op.drop_table('seller_balances')
    op.drop_table('monthly_charges')
    op.drop_table('seller_advances')
    op.drop_table('document_verification')
    op.drop_table('vehicle_documents')
    op.drop_table('vehicle_images')
    op.drop_table('vehicles')
    op.drop_table('buyer_profiles')
    op.drop_table('seller_profiles')
    op.drop_table('users')
    
    # Drop enums
    sa.Enum(name='notificationtype').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='refundstatus').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='transactionstatus').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='paymentmethod').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='transactiontype').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='paymentstatus').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='documentverificationstatus').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='documenttype').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='conditionrating').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='transmissiontype').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='fueltype').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='listingstatus').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='verificationstatus').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='userrole').drop(op.get_bind(), checkfirst=True)
