"""
Subscription Router

Endpoints for buyer subscription purchase, verification, and contact unlocking.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_buyer
from app.models.user import User
from app.services.subscription_service import SubscriptionService
from app.schemas.subscription import (
    SubscriptionPurchaseRequest,
    SubscriptionPurchaseResponse,
    SubscriptionVerificationRequest,
    SubscriptionVerificationResponse,
    SubscriptionStatusResponse,
    ContactUnlockRequest,
    ContactUnlockResponse,
    UnlockedContactsHistoryResponse,
)

router = APIRouter(prefix="/subscriptions", tags=["Subscriptions"])


# ========== SUBSCRIPTION PURCHASE ENDPOINTS ==========

@router.post(
    "/purchase",
    response_model=SubscriptionPurchaseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Purchase subscription",
    description="Create Razorpay payment order for buyer subscription purchase (₹1,000 for 7 days, 5 contacts)."
)
def purchase_subscription(
    request: SubscriptionPurchaseRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_buyer)
):
    """
    Create Razorpay payment order for subscription purchase.
    
    **Subscription Details:**
    - Amount: ₹1,000 (fixed)
    - Duration: 7 days
    - Max contacts: 5 unique sellers
    
    **Flow:**
    1. Backend creates Razorpay order
    2. Returns order_id to frontend
    3. Frontend shows Razorpay checkout
    4. User completes payment on Razorpay
    5. Frontend calls verify endpoint
    
    **Response includes:**
    - order_id: Pass to Razorpay checkout
    - razorpay_key_id: Your Razorpay key
    - amount: ₹1,000
    - subscription_id: Created subscription ID (pending payment)
    
    **Authorization:** Buyer role required
    """
    
    service = SubscriptionService(db)
    return service.create_subscription_order(buyer_id=current_user.buyer_profile.id)


@router.post(
    "/verify",
    response_model=SubscriptionVerificationResponse,
    summary="Verify subscription payment",
    description="Verify Razorpay payment and activate subscription."
)
def verify_subscription(
    request: SubscriptionVerificationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_buyer)
):
    """
    Verify Razorpay payment signature and activate subscription.
    
    **Critical Security:**
    - Verifies HMAC-SHA256 signature
    - Only Razorpay knows the secret key
    - Prevents payment fraud
    
    **On Success:**
    1. Updates payment transaction
    2. Activates subscription (7 days from now)
    3. Returns activation details
    
    **Frontend sends:**
    - razorpay_order_id: From purchase response
    - razorpay_payment_id: From Razorpay checkout
    - razorpay_signature: From Razorpay checkout
    
    **Authorization:** Buyer role required
    """
    
    service = SubscriptionService(db)
    return service.verify_subscription_payment(
        razorpay_order_id=request.razorpay_order_id,
        razorpay_payment_id=request.razorpay_payment_id,
        razorpay_signature=request.razorpay_signature,
        buyer_id=current_user.buyer_profile.id
    )


# ========== SUBSCRIPTION STATUS ENDPOINT ==========

@router.get(
    "/status",
    response_model=SubscriptionStatusResponse,
    summary="Get subscription status",
    description="Get current subscription status with days remaining and contact counts."
)
def get_subscription_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_buyer)
):
    """
    Get current subscription status for buyer.
    
    **Returns:**
    - Active subscription details with days_remaining
    - Contact usage (used/remaining out of 5)
    - Or null fields if no active subscription
    
    **Use cases:**
    - Buyer dashboard
    - Check before unlocking contact
    - Show "Purchase Subscription" prompt
    
    **Example Response (Active):**
    ```json
    {
      "has_active_subscription": true,
      "subscription_id": 42,
      "start_date": "2026-12-09T00:00:00",
      "end_date": "2026-12-16T00:00:00",
      "days_remaining": 5,
      "max_contacts": 5,
      "used_contacts": 3,
      "remaining_contacts": 2
    }
    ```
    
    **Example Response (No Subscription):**
    ```json
    {
      "has_active_subscription": false,
      "subscription_id": null,
      "days_remaining": null,
      "used_contacts": null,
      "remaining_contacts": null
    }
    ```
    
    **Authorization:** Buyer role required
    """
    
    service = SubscriptionService(db)
    return service.get_subscription_status(buyer_id=current_user.buyer_profile.id)


# ========== CONTACT UNLOCKING ENDPOINTS ==========

@router.post(
    "/unlock-contact",
    response_model=ContactUnlockResponse,
    summary="Unlock seller contact",
    description="Unlock seller contact for a vehicle (requires active subscription)."
)
def unlock_seller_contact(
    request: ContactUnlockRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_buyer)
):
    """
    Unlock seller contact for a vehicle.
    
    **Business Rules:**
    1. Must have active subscription (7 days validity)
    2. Vehicle must be ACTIVE status
    3. Maximum 5 UNIQUE sellers per subscription
    4. Same seller across multiple vehicles = 1 count
    
    **Flow:**
    - Check active subscription exists
    - Check vehicle is ACTIVE
    - Check if seller already unlocked (no new count)
    - If new seller, check contact limit (5 max)
    - Create unlock record
    - Return seller contact details (phone, name, city)
    
    **Response Fields:**
    - success: Whether unlock succeeded
    - already_unlocked: Whether this seller was already unlocked (no new count)
    - seller_contact: Phone and details (only if successful)
    - used_contacts: Total unique sellers unlocked
    - remaining_contacts: Remaining unique sellers available
    
    **Example Request:**
    ```json
    {
      "vehicle_id": 101
    }
    ```
    
    **Example Response (New Seller):**
    ```json
    {
      "success": true,
      "message": "Contact unlocked successfully! You have 2 unique seller contacts remaining.",
      "already_unlocked": false,
      "seller_contact": {
        "seller_id": 5,
        "full_name": "John Doe",
        "phone": "9876543210",
        "city": "Mumbai",
        "state": "Maharashtra"
      },
      "used_contacts": 3,
      "remaining_contacts": 2
    }
    ```
    
    **Example Response (Already Unlocked):**
    ```json
    {
      "success": true,
      "message": "Seller contact already unlocked in your subscription.",
      "already_unlocked": true,
      "seller_contact": {...},
      "used_contacts": 3,
      "remaining_contacts": 2
    }
    ```
    
    **Error Cases:**
    - 402 Payment Required: No active subscription
    - 403 Forbidden: Contact limit reached (5/5)
    - 404 Not Found: Vehicle not found
    - 400 Bad Request: Vehicle not ACTIVE (expired, sold, etc.)
    
    **Authorization:** Buyer role required
    """
    
    service = SubscriptionService(db)
    return service.unlock_seller_contact(
        vehicle_id=request.vehicle_id,
        buyer_id=current_user.buyer_profile.id
    )


@router.get(
    "/unlocked-contacts",
    response_model=UnlockedContactsHistoryResponse,
    summary="Get unlocked contacts history",
    description="Get all unlocked contacts for current subscription."
)
def get_unlocked_contacts(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_buyer)
):
    """
    Get all unlocked contacts for buyer's current subscription.
    
    **Returns:**
    - List of all unlocked contacts with vehicle context
    - Total vehicles unlocked (may include duplicates from same seller)
    - Unique sellers unlocked (the count that matters for limit)
    
    **Use cases:**
    - "Who did I already contact?"
    - "What was the phone number for that seller?"
    - View unlock timeline
    
    **Example Response:**
    ```json
    {
      "subscription_id": 42,
      "total_unlocked": 8,
      "unique_sellers_unlocked": 4,
      "contacts": [
        {
          "vehicle_id": 101,
          "vehicle_title": "Honda City VX 2020",
          "seller_id": 5,
          "seller_name": "John Doe",
          "seller_phone": "9876543210",
          "seller_city": "Mumbai",
          "unlocked_at": "2026-12-09T10:30:00"
        },
        {
          "vehicle_id": 102,
          "vehicle_title": "Honda Civic EX 2021",
          "seller_id": 5,
          "seller_name": "John Doe",
          "seller_phone": "9876543210",
          "seller_city": "Mumbai",
          "unlocked_at": "2026-12-09T11:00:00"
        },
        ...
      ]
    }
    ```
    
    **Note:** Shows same seller appears multiple times (different vehicles)
    but unique count = 4 (what matters for the 5-contact limit)
    
    **Authorization:** Buyer role required
    """
    
    service = SubscriptionService(db)
    return service.get_unlocked_contacts_history(buyer_id=current_user.buyer_profile.id)


# Interview Explanation:
# ---------------------
# 
# Subscription Router Design:
# 
# 1. Endpoint Organization (5 endpoints):
#    Purchase Flow (2):
#    - POST /subscriptions/purchase - Create Razorpay order
#    - POST /subscriptions/verify - Verify payment and activate
#    
#    Status (1):
#    - GET /subscriptions/status - Check active subscription
#    
#    Contact Unlocking (2):
#    - POST /subscriptions/unlock-contact - Unlock seller contact
#    - GET /subscriptions/unlocked-contacts - View unlock history
# 
# 2. Why POST for unlock-contact?
#    - Creates UnlockedContact record (side effect)
#    - May increment used_contacts
#    - Has state change
#    - RESTful: POST = create resource
#    
#    Not GET because:
#    - GET should be idempotent (safe to call multiple times)
#    - Unlocking changes state (creates record, may increment count)
# 
# 3. Error Status Codes:
#    402 Payment Required:
#    - Specific to subscriptions
#    - "No active subscription"
#    - Frontend: Redirect to purchase page
#    
#    403 Forbidden:
#    - Has subscription but limit reached
#    - "Contact limit reached (5/5)"
#    - Frontend: Show "Purchase new subscription"
#    
#    404 Not Found:
#    - Vehicle doesn't exist
#    - Frontend: Show "Vehicle not available"
#    
#    400 Bad Request:
#    - Vehicle exists but not ACTIVE
#    - "Vehicle is not available. Status: EXPIRED"
#    - Frontend: Show status reason
# 
# 4. SubscriptionPurchaseRequest Empty:
#    Current: No fields needed (fixed ₹1,000, 7 days, 5 contacts)
#    
#    Future extensibility:
#    class SubscriptionPurchaseRequest(BaseModel):
#        tier: str = "BASIC"  # BASIC, PREMIUM, ENTERPRISE
#        
#    Frontend:
#    {
#      "tier": "PREMIUM"  # ₹2,000 for 10 contacts
#    }
#    
#    Backward compatible: Empty request still valid
# 
# 5. Frontend Integration Example:
#    
#    // Step 1: Purchase subscription
#    const purchaseResponse = await fetch('/api/v1/subscriptions/purchase', {
#      method: 'POST',
#      headers: {
#        'Authorization': `Bearer ${buyerToken}`,
#        'Content-Type': 'application/json'
#      },
#      body: JSON.stringify({})
#    });
#    
#    const { order_id, amount, razorpay_key_id } = await purchaseResponse.json();
#    
#    // Step 2: Show Razorpay checkout
#    const razorpay = new Razorpay({
#      key: razorpay_key_id,
#      order_id: order_id,
#      amount: amount * 100,  // Convert to paise
#      handler: async function(response) {
#        // Step 3: Verify payment
#        await fetch('/api/v1/subscriptions/verify', {
#          method: 'POST',
#          body: JSON.stringify({
#            razorpay_order_id: response.razorpay_order_id,
#            razorpay_payment_id: response.razorpay_payment_id,
#            razorpay_signature: response.razorpay_signature
#          })
#        });
#        
#        // Redirect to vehicle search
#        window.location.href = '/search';
#      }
#    });
#    razorpay.open();
# 
# 6. Contact Unlock Frontend Flow:
#    
#    // Before showing "Contact Seller" button, check status
#    const status = await fetch('/api/v1/subscriptions/status');
#    const { has_active_subscription, remaining_contacts } = await status.json();
#    
#    if (!has_active_subscription) {
#      showButton('Purchase Subscription - ₹1,000');
#    } else if (remaining_contacts > 0) {
#      showButton(`Show Contact (${remaining_contacts} left)`);
#    } else {
#      showButton('Contact Limit Reached - Buy New');
#    }
#    
#    // On button click
#    const unlockResponse = await fetch('/api/v1/subscriptions/unlock-contact', {
#      method: 'POST',
#      body: JSON.stringify({ vehicle_id: 101 })
#    });
#    
#    if (unlockResponse.ok) {
#      const { seller_contact, already_unlocked } = await unlockResponse.json();
#      
#      if (already_unlocked) {
#        showMessage('Contact available (seller already unlocked)');
#      } else {
#        showMessage('Contact unlocked! (-1 remaining)');
#        playAnimation();
#      }
#      
#      showSellerContact(seller_contact.full_name, seller_contact.phone);
#    } else if (unlockResponse.status === 402) {
#      redirectToPurchase();
#    } else if (unlockResponse.status === 403) {
#      showMessage('Contact limit reached. Purchase new subscription.');
#    }
# 
# 7. already_unlocked Flag UX:
#    Without flag:
#    - User clicks "Show Contact"
#    - Contact shows
#    - Used contacts: 3 → 3 (no change)
#    - User confused: "Did it work?"
#    
#    With flag:
#    - already_unlocked=true
#    - Message: "Contact available (seller already unlocked)"
#    - User understands: No new count used
#    - Clear UX
# 
# 8. Unlocked Contacts History:
#    Use case: Buyer viewing past contacts
#    
#    Frontend display:
#    ```
#    Your Unlocked Contacts (4 unique sellers from 8 vehicles)
#    
#    1. Honda City VX 2020
#       Seller: John Doe | 📞 9876543210
#       Unlocked: Dec 9, 2026 10:30 AM
#    
#    2. Honda Civic EX 2021
#       Seller: John Doe | 📞 9876543210  ← Same seller!
#       Unlocked: Dec 9, 2026 11:00 AM
#    
#    3. Toyota Camry LE 2019
#       Seller: Jane Smith | 📞 9876543211
#       Unlocked: Dec 9, 2026 12:15 PM
#    ```
#    
#    Shows: Unlocked 8 vehicles, but only 4 unique sellers count
# 
# 9. Authorization Pattern:
#    All endpoints: require_buyer dependency
#    
#    Automatically:
#    - Verifies JWT token
#    - Checks user is active
#    - Checks role is BUYER
#    - Injects current_user
#    
#    If not buyer:
#    - Returns 403 Forbidden
#    - Prevents sellers from purchasing subscriptions
# 
# 10. OpenAPI Documentation:
#     All endpoints have:
#     - summary: Short description
#     - description: Detailed explanation
#     - Docstrings: Example requests/responses
#     - Response models: Pydantic schemas
#     
#     Auto-generates:
#     - Swagger UI: /api/v1/docs
#     - ReDoc: /api/v1/redoc
#     - Try-it-out functionality
#     
#     Benefits:
#     - Frontend developers know exact request/response format
#     - API testing without Postman
#     - Generated client SDKs (TypeScript, Python, etc.)

