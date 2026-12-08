"""
Sold Vehicle and Refund Models

Handles the vehicle sold workflow and seller refund processing:
1. Seller marks vehicle as sold
2. System calculates closing charge (3-5%)
3. System calculates refund amount
4. Refund initiated through payment gateway
"""

from datetime import datetime
from sqlalchemy import Column, Integer, DateTime, ForeignKey, Enum as SQLEnum, Numeric, Text, String
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class RefundStatus(str, enum.Enum):
    """Refund processing status."""
    PENDING = "PENDING"
    INITIATED = "INITIATED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class SoldVehicle(Base):
    """
    Record of sold vehicle and financial closure.
    
    When seller marks vehicle as sold:
    1. Vehicle status → SOLD
    2. Calculate closing charge (3-5% of original advance)
    3. Calculate refund = original_advance - total_deductions - closing_charge
    4. Create SoldVehicle record
    5. If refund > 0: Initiate refund
    
    Financial Calculation Example:
    - Original advance: ₹1,00,000
    - Monthly deductions (5 months × ₹10,000): ₹50,000
    - Closing charge (3%): ₹3,000
    - Refund: ₹1,00,000 - ₹50,000 - ₹3,000 = ₹47,000
    
    Relationships:
    - ONE vehicle
    - ONE seller
    - ONE refund record (if refund initiated)
    """
    
    __tablename__ = "sold_vehicles"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Keys
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    seller_id = Column(Integer, ForeignKey("seller_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Original Financial Information
    selling_price = Column(Numeric(precision=12, scale=2), nullable=False)
    original_advance = Column(Numeric(precision=12, scale=2), nullable=False)
    total_monthly_deductions = Column(Numeric(precision=12, scale=2), default=0, nullable=False)
    
    # Closing Charge Calculation
    closing_charge_percentage = Column(Integer, nullable=False)  # e.g., 3 for 3%
    closing_charge_amount = Column(Numeric(precision=12, scale=2), nullable=False)
    
    # Refund Calculation
    refund_amount = Column(Numeric(precision=12, scale=2), nullable=False)
    refund_status = Column(SQLEnum(RefundStatus), default=RefundStatus.PENDING, nullable=False, index=True)
    
    # Dates
    sold_date = Column(DateTime, nullable=False)  # When seller marked as sold
    closure_date = Column(DateTime, default=datetime.utcnow, nullable=False)  # When closure calculated
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    vehicle = relationship("Vehicle", back_populates="sold_vehicle")
    seller = relationship("SellerProfile", back_populates="sold_vehicles")
    
    # One-to-One with Refund
    refund = relationship(
        "Refund",
        back_populates="sold_vehicle",
        uselist=False,
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<SoldVehicle(id={self.id}, vehicle_id={self.vehicle_id}, refund_amount={self.refund_amount}, status='{self.refund_status}')>"


class Refund(Base):
    """
    Refund processing record.
    
    Created when eligible seller refund is initiated.
    Tracks refund through payment gateway (Razorpay).
    
    Refund workflow:
    1. Vehicle marked as sold
    2. SoldVehicle record created with refund_amount
    3. If refund_amount > 0: Create Refund record
    4. Initiate refund via Razorpay API
    5. Update status based on gateway response
    6. Notify seller
    
    Relationships:
    - ONE sold_vehicle
    - ONE seller
    - ONE payment_transaction (for refund)
    """
    
    __tablename__ = "refunds"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Keys
    sold_vehicle_id = Column(Integer, ForeignKey("sold_vehicles.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    seller_id = Column(Integer, ForeignKey("seller_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    payment_transaction_id = Column(Integer, ForeignKey("payment_transactions.id"), nullable=True, index=True)
    
    # Refund Information
    refund_amount = Column(Numeric(precision=12, scale=2), nullable=False)
    
    # Payment Gateway Information
    gateway_refund_id = Column(String(255), nullable=True, unique=True, index=True)
    refund_status = Column(SQLEnum(RefundStatus), default=RefundStatus.PENDING, nullable=False, index=True)
    
    # Failure Information
    failure_reason = Column(Text, nullable=True)
    
    # Timestamps
    initiated_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    sold_vehicle = relationship("SoldVehicle", back_populates="refund")
    seller = relationship("SellerProfile", back_populates="refunds")
    
    def __repr__(self):
        return f"<Refund(id={self.id}, seller_id={self.seller_id}, amount={self.refund_amount}, status='{self.refund_status}')>"


# Interview Explanation:
# ---------------------
# 
# Sold Vehicle Financial Closure:
# 
# 1. Complete Financial Example:
#    Vehicle: Honda City
#    Selling Price: ₹10,00,000
#    
#    Initial Advance (10%): ₹1,00,000
#    Listed for: 5 months
#    Monthly Charge (1%): ₹10,000 per month
#    Total Deductions: 5 × ₹10,000 = ₹50,000
#    
#    Seller marks as SOLD:
#    Closing Charge (3%): ₹1,00,000 × 3% = ₹3,000
#    
#    Refund Calculation:
#    Original Advance:        ₹1,00,000
#    - Monthly Deductions:    - ₹50,000
#    - Closing Charge:        - ₹3,000
#    = Refund Amount:         = ₹47,000
#    
#    SQL:
#    INSERT INTO sold_vehicles (
#        vehicle_id, seller_id,
#        original_advance, total_monthly_deductions,
#        closing_charge_amount, refund_amount
#    ) VALUES (
#        123, 456,
#        100000, 50000,
#        3000, 47000
#    )
# 
# 2. Why separate SoldVehicle and Refund tables?
#    - SoldVehicle: Financial closure calculation (always created)
#    - Refund: Refund processing (only if refund_amount > 0)
#    
#    Cases where no refund:
#    - Balance already exhausted
#    - Deductions + closing = original advance
#    - Example: Vehicle listed for 10 months, all advance used
#    
#    Still need SoldVehicle record:
#    - Audit trail
#    - Know when sold
#    - Financial reconciliation
# 
# 3. Closing Charge Percentage:
#    Current: 3-5% (configurable)
#    Stored per record: closing_charge_percentage
#    
#    Why store percentage?
#    - Rule might change over time
#    - Need to know what percentage was applied
#    - Audit and transparency
#    - Example: Vehicle A sold with 3%, Vehicle B with 5%
# 
# 4. Refund Status Tracking:
#    PENDING: Calculated, not yet initiated
#    INITIATED: API call made to Razorpay
#    PROCESSING: Razorpay processing refund
#    COMPLETED: Money transferred to seller
#    FAILED: Refund failed (bank issue, etc.)
#    CANCELLED: Seller cancelled or admin intervention
#    
#    Why track status?
#    - Know current state
#    - Customer support
#    - Retry failed refunds
#    - Financial reconciliation
# 
# 5. Payment Gateway Integration:
#    gateway_refund_id: Razorpay refund ID
#    Example: "rfnd_MNopQrStUv5678"
#    
#    Use Razorpay Refund API:
#    POST /payments/{payment_id}/refund
#    {
#        "amount": 47000,
#        "speed": "normal"
#    }
#    
#    Response:
#    {
#        "id": "rfnd_MNopQrStUv5678",
#        "status": "processed"
#    }
#    
#    Store refund ID for:
#    - Track refund status
#    - Query Razorpay
#    - Customer support
#    - Reconciliation
# 
# 6. Refund Timeline:
#    initiated_at: When API call made
#    completed_at: When money received by seller
#    
#    Typical timeline:
#    - Instant refunds: Same day
#    - Normal refunds: 5-7 business days
#    - Bank delays: Up to 10 days
#    
#    Important for:
#    - Setting seller expectations
#    - Customer support
#    - SLA tracking
# 
# 7. Failure Handling:
#    failure_reason: Why refund failed
#    Examples:
#    - "Invalid bank account"
#    - "Payment ID expired"
#    - "Gateway timeout"
#    - "Insufficient balance" (rare, but possible)
#    
#    Actions on failure:
#    - Notify admin
#    - Manual intervention
#    - Retry with corrected information
#    - Contact seller for updated bank details
# 
# 8. Zero Refund Scenario:
#    Original Advance: ₹1,00,000
#    Deductions: ₹97,000
#    Closing: ₹3,000
#    Refund: ₹0
#    
#    Still create SoldVehicle record:
#    - Mark vehicle as sold
#    - Financial closure
#    - Audit trail
#    
#    Don't create Refund record:
#    - Nothing to refund
#    - Saves unnecessary records
#    - Conditional: if refund_amount > 0
# 
# 9. Negative Refund Scenario (Edge Case):
#    What if deductions + closing > advance?
#    Example: Balance manipulation bug
#    
#    Prevention:
#    - Monthly charge stops when balance = 0
#    - Listing expires before negative balance
#    - Business logic prevents this
#    
#    But if happens:
#    - Set refund_amount = 0 (can't have negative refund)
#    - Log anomaly
#    - Alert admin
#    - Investigate issue
# 
# 10. Unique Constraints:
#     sold_vehicle_id UNIQUE in Refund table:
#     - Each sold vehicle can have only ONE refund
#     - Prevents duplicate refund processing
#     - Critical for financial integrity
#     
#     gateway_refund_id UNIQUE:
#     - Each Razorpay refund ID is unique
#     - Prevents duplicate tracking
#     - Database enforces uniqueness
