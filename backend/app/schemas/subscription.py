"""
Subscription Schemas

Pydantic schemas for buyer subscription purchase, verification, and contact unlocking.
"""

from pydantic import BaseModel, Field, field_validator
from datetime import datetime
from decimal import Decimal
from typing import Optional


# ========== SUBSCRIPTION PURCHASE SCHEMAS ==========

class SubscriptionPurchaseRequest(BaseModel):
    """
    Request to purchase subscription.
    
    Currently no fields needed - amount is fixed at ₹1,000 and duration is 7 days.
    This schema exists for future extensibility (e.g., different subscription tiers).
    """
    pass


class SubscriptionPurchaseResponse(BaseModel):
    """
    Response after creating subscription payment order.
    
    Contains Razorpay order details for frontend checkout.
    """
    order_id: str = Field(..., description="Razorpay order ID for payment")
    amount: Decimal = Field(..., description="Subscription amount (₹1,000)")
    currency: str = Field(default="INR", description="Currency code")
    razorpay_key_id: str = Field(..., description="Razorpay public key ID for frontend")
    subscription_id: int = Field(..., description="Created subscription ID (pending payment)")
    
    class Config:
        from_attributes = True


class SubscriptionVerificationRequest(BaseModel):
    """
    Request to verify subscription payment.
    
    Sent from frontend after Razorpay checkout completes.
    """
    razorpay_order_id: str = Field(..., description="Razorpay order ID")
    razorpay_payment_id: str = Field(..., description="Razorpay payment ID")
    razorpay_signature: str = Field(..., description="Razorpay signature for verification")


class SubscriptionVerificationResponse(BaseModel):
    """
    Response after verifying subscription payment.
    """
    success: bool = Field(..., description="Whether verification succeeded")
    message: str = Field(..., description="Success or error message")
    subscription_id: int = Field(..., description="Activated subscription ID")
    start_date: datetime = Field(..., description="Subscription start date")
    end_date: datetime = Field(..., description="Subscription end date (7 days)")
    max_contacts: int = Field(default=5, description="Maximum unique sellers to unlock")
    
    class Config:
        from_attributes = True


# ========== SUBSCRIPTION STATUS SCHEMAS ==========

class SubscriptionStatusResponse(BaseModel):
    """
    Current subscription status for buyer.
    
    Shows active subscription details or null if no active subscription.
    """
    has_active_subscription: bool = Field(..., description="Whether buyer has active subscription")
    subscription_id: Optional[int] = Field(None, description="Active subscription ID")
    start_date: Optional[datetime] = Field(None, description="Subscription start date")
    end_date: Optional[datetime] = Field(None, description="Subscription end date")
    days_remaining: Optional[int] = Field(None, description="Days until expiry")
    max_contacts: Optional[int] = Field(None, description="Maximum unique sellers")
    used_contacts: Optional[int] = Field(None, description="Unique sellers unlocked so far")
    remaining_contacts: Optional[int] = Field(None, description="Remaining unique sellers to unlock")
    
    class Config:
        from_attributes = True


# ========== CONTACT UNLOCKING SCHEMAS ==========

class ContactUnlockRequest(BaseModel):
    """
    Request to unlock seller contact for a vehicle.
    """
    vehicle_id: int = Field(..., gt=0, description="Vehicle ID to unlock seller contact for")


class SellerContactDetails(BaseModel):
    """
    Unlocked seller contact information.
    
    CRITICAL: Only return after successful unlock with active subscription.
    """
    seller_id: int = Field(..., description="Seller ID")
    full_name: str = Field(..., description="Seller full name")
    phone: str = Field(..., description="Seller phone number")
    city: str = Field(..., description="Seller city")
    state: str = Field(..., description="Seller state")
    
    class Config:
        from_attributes = True


class ContactUnlockResponse(BaseModel):
    """
    Response after unlocking seller contact.
    """
    success: bool = Field(..., description="Whether unlock succeeded")
    message: str = Field(..., description="Success message or reason for failure")
    already_unlocked: bool = Field(..., description="Whether this seller was already unlocked (no new count)")
    seller_contact: Optional[SellerContactDetails] = Field(None, description="Seller contact details (if successful)")
    used_contacts: int = Field(..., description="Total unique sellers unlocked")
    remaining_contacts: int = Field(..., description="Remaining unique sellers available")
    
    class Config:
        from_attributes = True


# ========== UNLOCKED CONTACTS HISTORY SCHEMAS ==========

class UnlockedContactInfo(BaseModel):
    """
    Information about a previously unlocked contact.
    """
    vehicle_id: int = Field(..., description="Vehicle ID")
    vehicle_title: str = Field(..., description="Vehicle title (brand model variant)")
    seller_id: int = Field(..., description="Seller ID")
    seller_name: str = Field(..., description="Seller full name")
    seller_phone: str = Field(..., description="Seller phone")
    seller_city: str = Field(..., description="Seller city")
    unlocked_at: datetime = Field(..., description="When contact was unlocked")
    
    class Config:
        from_attributes = True


class UnlockedContactsHistoryResponse(BaseModel):
    """
    List of all unlocked contacts for current subscription.
    """
    subscription_id: int = Field(..., description="Subscription ID")
    total_unlocked: int = Field(..., description="Total vehicles unlocked (may include duplicates from same seller)")
    unique_sellers_unlocked: int = Field(..., description="Unique sellers unlocked (the count that matters)")
    contacts: list[UnlockedContactInfo] = Field(default_factory=list, description="List of unlocked contacts")
    
    class Config:
        from_attributes = True


# Interview Explanation:
# ---------------------
# 
# Subscription Schema Design:
# 
# 1. Why SubscriptionPurchaseRequest is empty?
#    - Current: Fixed ₹1,000 for 7 days with 5 contacts
#    - Future: Could have tiers (Basic, Premium, Enterprise)
#    - Example future request:
#      {
#        "subscription_tier": "PREMIUM",  # ₹2,000 for 10 contacts
#        "duration_days": 15
#      }
#    - Schema extensibility: Add fields later without breaking existing code
# 
# 2. Payment Flow (3 steps):
#    Step 1: POST /subscriptions/purchase
#    Request: {} (empty)
#    Response: {
#      "order_id": "order_razorpay_123",
#      "amount": 1000.00,
#      "razorpay_key_id": "rzp_live_key",
#      "subscription_id": 42
#    }
#    
#    Step 2: Frontend Razorpay checkout
#    - Shows payment UI
#    - User enters card details
#    - Razorpay processes payment
#    - Returns payment_id and signature
#    
#    Step 3: POST /subscriptions/verify
#    Request: {
#      "razorpay_order_id": "order_razorpay_123",
#      "razorpay_payment_id": "pay_razorpay_456",
#      "razorpay_signature": "abc123..."
#    }
#    Response: {
#      "success": true,
#      "subscription_id": 42,
#      "start_date": "2026-12-09T00:00:00",
#      "end_date": "2026-12-16T00:00:00",
#      "max_contacts": 5
#    }
# 
# 3. Subscription Status Response:
#    Active subscription:
#    {
#      "has_active_subscription": true,
#      "subscription_id": 42,
#      "days_remaining": 5,
#      "used_contacts": 3,
#      "remaining_contacts": 2
#    }
#    
#    No subscription:
#    {
#      "has_active_subscription": false,
#      "subscription_id": null,
#      "days_remaining": null,
#      ...
#    }
# 
# 4. Contact Unlock Flow:
#    Request: POST /subscriptions/unlock-contact
#    {
#      "vehicle_id": 101
#    }
#    
#    Response (new seller):
#    {
#      "success": true,
#      "message": "Contact unlocked successfully",
#      "already_unlocked": false,
#      "seller_contact": {
#        "seller_id": 5,
#        "full_name": "John Doe",
#        "phone": "9876543210",
#        "city": "Mumbai"
#      },
#      "used_contacts": 3,
#      "remaining_contacts": 2
#    }
#    
#    Response (already unlocked):
#    {
#      "success": true,
#      "message": "Seller contact already unlocked",
#      "already_unlocked": true,
#      "seller_contact": {...},
#      "used_contacts": 3,  # No change
#      "remaining_contacts": 2
#    }
#    
#    Response (limit reached):
#    {
#      "success": false,
#      "message": "Contact limit reached (5/5). Purchase new subscription.",
#      "already_unlocked": false,
#      "seller_contact": null,
#      "used_contacts": 5,
#      "remaining_contacts": 0
#    }
# 
# 5. Why separate already_unlocked flag?
#    Frontend behavior:
#    - already_unlocked=false: "Contact unlocked! (-1 remaining)"
#    - already_unlocked=true: "Contact available (seller already unlocked)"
#    - success=false: "Cannot unlock - purchase subscription"
#    
#    UX clarity: User knows whether they "spent" a contact
# 
# 6. SellerContactDetails security:
#    ONLY returned after successful unlock check:
#    - Active subscription verified
#    - Contact limit not exceeded
#    - Seller belongs to vehicle
#    
#    Never expose phone in search results or vehicle details!
# 
# 7. UnlockedContactsHistoryResponse:
#    Shows all unlocked contacts for current subscription
#    
#    Use case:
#    - Buyer: "Who did I already contact?"
#    - Shows vehicle context + seller info
#    - Total vs unique: Buyer sees "unlocked 8 vehicles from 4 sellers"
#    
#    Example:
#    {
#      "subscription_id": 42,
#      "total_unlocked": 8,  # 8 vehicles
#      "unique_sellers_unlocked": 4,  # 4 different sellers
#      "contacts": [
#        {
#          "vehicle_id": 101,
#          "vehicle_title": "Honda City VX 2020",
#          "seller_name": "John Doe",
#          "seller_phone": "9876543210",
#          "unlocked_at": "2026-12-09T10:30:00"
#        },
#        {
#          "vehicle_id": 102,
#          "vehicle_title": "Honda Civic EX 2021",
#          "seller_name": "John Doe",  # Same seller!
#          "seller_phone": "9876543210",
#          "unlocked_at": "2026-12-09T11:00:00"
#        },
#        ...
#      ]
#    }
# 
# 8. Field Validators:
#    - vehicle_id: gt=0 ensures positive integer
#    - Pydantic auto-validates types
#    - HTTPException raised if validation fails (422 status)
# 
# 9. Config class with from_attributes:
#    Allows Pydantic to convert SQLAlchemy models:
#    
#    # Service layer
#    seller_profile = db.query(SellerProfile).first()
#    contact = SellerContactDetails.model_validate(seller_profile)
#    
#    # Pydantic maps: seller_profile.full_name → contact.full_name
#    
#    Without from_attributes: Would need manual dict conversion
# 
# 10. Why Decimal for amount?
#     Python float has precision issues:
#     1000.00 + 0.01 + 0.01 + ... = 1000.0199999997
#     
#     Decimal exact:
#     Decimal("1000.00") + Decimal("0.01") = Decimal("1000.01")
#     
#     Critical for financial calculations

