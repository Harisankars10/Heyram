"""
Financial Models - Seller Advance, Monthly Charges, and Balances

These models handle the seller payment system:
1. Seller pays 10-12% advance to list vehicle
2. Platform deducts 1% monthly charge
3. Balance tracked per vehicle
4. When balance exhausted, listing expires
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Enum as SQLEnum, Numeric, Boolean, UniqueConstraint
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class PaymentStatus(str, enum.Enum):
    """Payment status for all payment types."""
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"


class SellerAdvance(Base):
    """
    Seller advance payment record.
    
    When a seller wants to activate a listing, they pay an advance
    (10-12% of selling price). This advance is used to cover monthly charges.
    
    Workflow:
    1. Vehicle approved by admin
    2. System calculates advance amount
    3. Payment order created (Razorpay)
    4. Seller pays
    5. Payment verified
    6. SellerAdvance record created
    7. SellerBalance record created
    8. Vehicle status → ACTIVE
    
    Relationships:
    - ONE seller
    - ONE vehicle
    """
    
    __tablename__ = "seller_advances"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Keys
    seller_id = Column(Integer, ForeignKey("seller_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    
    # Advance Calculation
    advance_percentage = Column(Integer, nullable=False)  # e.g., 10 for 10%
    selling_price = Column(Numeric(precision=12, scale=2), nullable=False)
    advance_amount = Column(Numeric(precision=12, scale=2), nullable=False)
    
    # Payment Information
    payment_status = Column(SQLEnum(PaymentStatus), default=PaymentStatus.PENDING, nullable=False, index=True)
    payment_reference = Column(String(255), nullable=True)  # Razorpay order/payment ID
    
    # Timestamps
    paid_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    seller = relationship("SellerProfile", back_populates="seller_advances")
    vehicle = relationship("Vehicle", back_populates="seller_advance")
    
    def __repr__(self):
        return f"<SellerAdvance(id={self.id}, vehicle_id={self.vehicle_id}, amount={self.advance_amount}, status='{self.payment_status}')>"


class MonthlyCharge(Base):
    """
    Monthly listing charge record.
    
    Every month on the 1st, the system:
    1. Finds all ACTIVE vehicles
    2. Calculates monthly charge (1% of selling price)
    3. Checks seller's advance balance
    4. If sufficient: deducts charge, creates record
    5. If insufficient: expires listing
    
    IMPORTANT: Unique constraint on (vehicle_id, charge_month, charge_year)
    prevents duplicate charges for the same month.
    
    Relationships:
    - ONE vehicle
    - ONE seller
    """
    
    __tablename__ = "monthly_charges"
    __table_args__ = (
        UniqueConstraint('vehicle_id', 'charge_month', 'charge_year', name='unique_monthly_charge'),
    )
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Keys
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    seller_id = Column(Integer, ForeignKey("seller_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Charge Period
    charge_month = Column(Integer, nullable=False)  # 1-12
    charge_year = Column(Integer, nullable=False)   # e.g., 2026
    
    # Charge Calculation
    charge_amount = Column(Numeric(precision=12, scale=2), nullable=False)
    charge_basis = Column(String(50), nullable=False)  # "SELLING_PRICE" or "REMAINING_BALANCE"
    
    # Deduction Method
    deducted_from_advance = Column(Boolean, default=True, nullable=False)
    payment_status = Column(SQLEnum(PaymentStatus), default=PaymentStatus.COMPLETED, nullable=False)
    
    # Timestamps
    deducted_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    vehicle = relationship("Vehicle", back_populates="monthly_charges")
    seller = relationship("SellerProfile", back_populates="monthly_charges")
    
    def __repr__(self):
        return f"<MonthlyCharge(id={self.id}, vehicle_id={self.vehicle_id}, {self.charge_month}/{self.charge_year}, amount={self.charge_amount})>"


class SellerBalance(Base):
    """
    Current advance balance per vehicle.
    
    This table tracks the remaining balance from seller's advance payment.
    - initial_advance: Original advance paid
    - total_deductions: Sum of all monthly charges
    - remaining_balance: initial_advance - total_deductions
    
    When remaining_balance reaches zero, vehicle listing expires.
    
    Relationships:
    - ONE vehicle (one balance per vehicle)
    - ONE seller
    """
    
    __tablename__ = "seller_balances"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Keys
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    seller_id = Column(Integer, ForeignKey("seller_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Balance Tracking
    initial_advance = Column(Numeric(precision=12, scale=2), nullable=False)
    total_deductions = Column(Numeric(precision=12, scale=2), default=0, nullable=False)
    remaining_balance = Column(Numeric(precision=12, scale=2), nullable=False)
    
    # Timestamps
    last_updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    vehicle = relationship("Vehicle", back_populates="seller_balance")
    seller = relationship("SellerProfile", back_populates="seller_balances")
    
    def __repr__(self):
        return f"<SellerBalance(id={self.id}, vehicle_id={self.vehicle_id}, remaining={self.remaining_balance})>"


# Interview Explanation:
# ---------------------
# 
# Seller Financial System:
# 
# 1. Why separate Advance, Charge, and Balance tables?
#    - Advance: One-time payment record (audit trail)
#    - Charge: Monthly deduction records (complete history)
#    - Balance: Current state (quick lookup)
#    
#    Alternative: Store everything in one table
#    Problem: Can't track monthly charges separately, hard to audit
# 
# 2. Advance Calculation Example:
#    Vehicle price: ₹10,00,000
#    Advance percentage: 10%
#    Advance amount: ₹1,00,000
#    
#    SQL:
#    INSERT INTO seller_advances (selling_price, advance_percentage, advance_amount)
#    VALUES (1000000, 10, 100000)
# 
# 3. Monthly Charge Calculation Example:
#    Vehicle price: ₹10,00,000
#    Monthly charge: 1%
#    Charge amount: ₹10,000 per month
#    
#    Balance after 5 months:
#    Initial: ₹1,00,000
#    Deductions: 5 × ₹10,000 = ₹50,000
#    Remaining: ₹50,000
#    
#    After 10 months: Balance = 0, Listing EXPIRED
# 
# 4. Unique Constraint Explanation:
#    UniqueConstraint('vehicle_id', 'charge_month', 'charge_year')
#    
#    Prevents: Charging same vehicle twice in same month
#    Example: Can't charge vehicle #123 twice for January 2026
#    
#    SQL:
#    UNIQUE (vehicle_id, charge_month, charge_year)
# 
# 5. Why store charge_basis?
#    Current: Charge = 1% of selling_price
#    Future option: Charge = 1% of remaining_balance
#    
#    Storing basis allows:
#    - Audit: Know how charge was calculated
#    - Flexibility: Change formula in future
#    - Transparency: Seller can see calculation method
# 
# 6. Payment Gateway Integration:
#    payment_reference: Stores Razorpay order/payment ID
#    Example: "order_MNopQrStUv1234"
#    
#    Use cases:
#    - Verify payment with Razorpay
#    - Issue refunds
#    - Reconcile transactions
#    - Customer support
# 
# 7. Numeric Type (Decimal):
#    Why not Float?
#    Float: 1000000.10 might become 1000000.09999999
#    Numeric: Exact decimal representation
#    
#    Critical for money:
#    - No rounding errors
#    - Exact calculations
#    - Legal compliance
# 
# 8. Cascade Delete Behavior:
#    Vehicle deleted → Delete advance, charges, balance
#    Maintains referential integrity
#    
#    But: What about financial audit?
#    Solution: Use "soft delete" for vehicles or archive financial records
#    before hard delete (implement in service layer)
# 
# 9. Balance Update Process:
#    1. Monthly charge created: amount = ₹10,000
#    2. Update seller_balances:
#       total_deductions += 10000
#       remaining_balance = initial_advance - total_deductions
#    3. If remaining_balance <= 0: Expire listing
#    
#    SQL:
#    UPDATE seller_balances
#    SET total_deductions = total_deductions + 10000,
#        remaining_balance = initial_advance - (total_deductions + 10000)
#    WHERE vehicle_id = 123
