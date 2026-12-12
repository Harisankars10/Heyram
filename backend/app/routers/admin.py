"""
Admin Router

API endpoints for administrative operations and platform management.
"""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, require_admin
from app.services.admin_service import AdminService
from app.models.user import User
from app.schemas.admin import (
    UserListResponse,
    UserStatusUpdateRequest,
    UserStatusUpdateResponse,
    PendingVehiclesResponse,
    VehicleApproveRequest,
    VehicleRejectRequest,
    VehicleSuspendRequest,
    VehicleCorrectionRequest,
    VehicleActionResponse,
    DocumentVerifyRequest,
    RefundProcessRequest,
    DashboardStats
)
from app.utils.response import success_response


router = APIRouter(prefix="/admin", tags=["Admin"])


# ========================================================================
# USER MANAGEMENT
# ========================================================================

@router.get(
    "/users",
    response_model=dict,
    summary="Get all users",
    description="""
    Get list of all platform users with filtering and pagination.
    
    **Admin Functionality:**
    View all registered users on the platform.
    
    **Filters:**
    - role: Filter by user role (SELLER, BUYER, ADMIN)
    - is_active: Filter by account status (true/false)
    
    **Pagination:**
    - limit: Max users per page (default: 50)
    - offset: Number of users to skip
    
    **Response:**
    - total: Total matching users
    - users: List of user items with profile info
    
    **Interview Explanation:**
    Admin dashboard needs to:
    1. View all platform users
    2. Filter by role to see sellers vs buyers
    3. Filter by status to find suspended accounts
    4. Paginated for performance with large datasets
    
    **Frontend Use:**
    ```javascript
    // Get all sellers
    GET /admin/users?role=SELLER&limit=50&offset=0
    
    // Get inactive users
    GET /admin/users?is_active=false
    
    // Pagination
    GET /admin/users?limit=20&offset=20  // Page 2
    ```
    
    **Performance:**
    - Indexed on role, is_active
    - Ordered by created_at DESC (newest first)
    - Includes profile info without N+1 queries
    
    **Security:**
    - Admin-only endpoint (require_admin dependency)
    - Sensitive user data (email, phone)
    - Audit log for access tracking
    """
)
async def get_users(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100, description="Maximum users to return"),
    offset: int = Query(0, ge=0, description="Number of users to skip"),
    role: str = Query(None, description="Filter by role (SELLER, BUYER, ADMIN)"),
    is_active: bool = Query(None, description="Filter by active status")
):
    """
    Get all users with filtering.
    
    Admin can view and manage all platform users.
    """
    admin_service = AdminService(db)
    users_response = admin_service.get_users(
        limit=limit,
        offset=offset,
        role=role,
        is_active=is_active
    )
    
    return success_response(
        data=users_response.model_dump(),
        message=f"Retrieved {users_response.total} users"
    )


@router.patch(
    "/users/{user_id}/status",
    response_model=dict,
    summary="Update user status",
    description="""
    Activate or suspend a user account.
    
    **Admin Functionality:**
    Control user access to the platform.
    
    **Actions:**
    - Activate: Enable user login and platform access
    - Suspend: Disable user login (for violations, fraud, etc.)
    
    **Process:**
    1. Admin provides user_id and new status
    2. Optional reason for action (transparency)
    3. System updates user.is_active
    4. Logs action in audit trail
    5. Sends notification to user
    
    **Effects:**
    - Suspended users cannot login
    - Existing sessions remain active until token expires
    - User's vehicles hidden from search if suspended
    
    **Interview Explanation:**
    Admin needs to control platform access:
    - Suspend fraudulent accounts
    - Suspend users violating terms
    - Reactivate after resolution
    - Transparent with reasons
    - Full audit trail for compliance
    
    **Frontend Use:**
    ```javascript
    // Suspend user
    PATCH /admin/users/123/status
    {
      "is_active": false,
      "reason": "Multiple fraud reports"
    }
    
    // Reactivate user
    PATCH /admin/users/123/status
    {
      "is_active": true,
      "reason": "Issue resolved, identity verified"
    }
    ```
    
    **Security:**
    - Admin-only operation
    - Requires reason (accountability)
    - Audit log tracks who/what/when
    - User notified of status change
    
    **Business Logic:**
    - Cannot suspend admin users
    - Cannot suspend yourself
    - Reason required for suspension
    - Reversible action (can reactivate)
    """
)
async def update_user_status(
    user_id: int,
    request: UserStatusUpdateRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    Update user active status.
    
    Admin can activate or suspend user accounts.
    """
    # Prevent self-suspension
    if user_id == admin_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot modify your own account status"
        )
    
    admin_service = AdminService(db)
    result = admin_service.update_user_status(
        user_id=user_id,
        is_active=request.is_active,
        admin_id=admin_user.id,
        reason=request.reason
    )
    
    return success_response(
        data=result.model_dump(),
        message=result.message
    )


# ========================================================================
# VEHICLE MANAGEMENT
# ========================================================================

@router.get(
    "/vehicles/pending",
    response_model=dict,
    summary="Get pending vehicles",
    description="""
    Get all vehicles awaiting admin approval.
    
    **Admin Functionality:**
    Vehicle approval workflow.
    
    **Process:**
    1. Seller submits vehicle for listing
    2. Vehicle status set to PENDING_APPROVAL
    3. Admin reviews vehicle in this list
    4. Admin approves or rejects
    
    **Response:**
    - total: Number of pending vehicles
    - vehicles: List with seller context
    
    **Interview Explanation:**
    Quality control mechanism:
    - Admin reviews all vehicle submissions
    - Prevents fake/duplicate/spam listings
    - Verifies images and documents
    - Maintains platform quality
    
    Order: FIFO (oldest first) for fair processing.
    
    **Frontend Use:**
    ```javascript
    // Get pending vehicles
    GET /admin/vehicles/pending?limit=20&offset=0
    
    // Admin dashboard shows count
    // Admin can click to review each vehicle
    // Shows seller info, images, documents
    ```
    
    **Performance:**
    - Filtered by status (indexed)
    - Ordered by created_at ASC
    - Includes seller profile data
    - Counts images and documents
    
    **Business Logic:**
    - Only PENDING_APPROVAL vehicles
    - Excludes already approved/rejected
    - Shows oldest first (FIFO queue)
    """
)
async def get_pending_vehicles(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100, description="Maximum vehicles to return"),
    offset: int = Query(0, ge=0, description="Number of vehicles to skip")
):
    """
    Get vehicles pending approval.
    
    Admin reviews and approves vehicle listings.
    """
    admin_service = AdminService(db)
    vehicles_response = admin_service.get_pending_vehicles(
        limit=limit,
        offset=offset
    )
    
    return success_response(
        data=vehicles_response.model_dump(),
        message=f"Retrieved {vehicles_response.total} pending vehicles"
    )


@router.post(
    "/vehicles/{vehicle_id}/approve",
    response_model=dict,
    summary="Approve vehicle",
    description="""
    Approve vehicle listing.
    
    **Admin Functionality:**
    After reviewing vehicle, admin approves for listing.
    
    **Process:**
    1. Admin reviews vehicle details
    2. Verifies images and documents
    3. Approves vehicle
    4. Status changes to ACTIVE
    5. Seller receives notification
    6. Vehicle appears in search results
    
    **Interview Explanation:**
    Approval workflow ensures quality:
    - Only verified vehicles go live
    - Prevents spam and fraud
    - Admin can add internal notes
    - Seller notified of approval
    - Audit trail for compliance
    
    **Frontend Use:**
    ```javascript
    // Approve vehicle
    POST /admin/vehicles/123/approve
    {
      "admin_notes": "All documents verified. Clear images. Approved."
    }
    ```
    
    **Effects:**
    - Vehicle becomes searchable
    - Seller can manage listing
    - Subscription starts (if applicable)
    - Monthly charges begin
    """
)
async def approve_vehicle(
    vehicle_id: int,
    request: VehicleApproveRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    Approve vehicle listing.
    
    Changes status to ACTIVE and notifies seller.
    """
    admin_service = AdminService(db)
    result = admin_service.approve_vehicle(
        vehicle_id=vehicle_id,
        admin_id=admin_user.id,
        admin_notes=request.admin_notes
    )
    
    return success_response(
        data=result.model_dump(),
        message=result.message
    )


@router.post(
    "/vehicles/{vehicle_id}/reject",
    response_model=dict,
    summary="Reject vehicle",
    description="""
    Reject vehicle listing.
    
    **Admin Functionality:**
    If vehicle doesn't meet quality standards, admin rejects.
    
    **Process:**
    1. Admin identifies issues
    2. Provides rejection reason
    3. Rejects vehicle
    4. Status changes to REJECTED
    5. Seller receives notification with reason
    6. Seller can fix and resubmit
    
    **Common Rejection Reasons:**
    - Unclear or insufficient images
    - Missing or invalid documents
    - Incorrect vehicle information
    - Duplicate listing
    - Suspected fraud
    - Incomplete details
    
    **Interview Explanation:**
    Quality control mechanism:
    - Clear feedback to seller
    - Transparent rejection reasons
    - Seller can improve and resubmit
    - Maintains platform standards
    - Audit trail for disputes
    
    **Frontend Use:**
    ```javascript
    // Reject vehicle
    POST /admin/vehicles/123/reject
    {
      "rejection_reason": "Images are unclear. Please upload high-quality photos.",
      "admin_notes": "RC document blurry, can't verify details."
    }
    ```
    
    **Effects:**
    - Vehicle not searchable
    - Seller notified with reason
    - Can resubmit after fixes
    - No charges applied
    """
)
async def reject_vehicle(
    vehicle_id: int,
    request: VehicleRejectRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    Reject vehicle listing.
    
    Changes status to REJECTED and notifies seller with reason.
    """
    admin_service = AdminService(db)
    result = admin_service.reject_vehicle(
        vehicle_id=vehicle_id,
        admin_id=admin_user.id,
        rejection_reason=request.rejection_reason,
        admin_notes=request.admin_notes
    )
    
    return success_response(
        data=result.model_dump(),
        message=result.message
    )


@router.post(
    "/vehicles/{vehicle_id}/request-correction",
    response_model=dict,
    summary="Request vehicle listing corrections",
)
async def request_vehicle_correction(
    vehicle_id: int,
    request: VehicleCorrectionRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Request seller corrections on a vehicle listing."""
    admin_service = AdminService(db)
    result = admin_service.request_vehicle_correction(
        vehicle_id=vehicle_id,
        admin_id=admin_user.id,
        correction_notes=request.correction_notes,
        admin_notes=request.admin_notes,
    )
    return success_response(data=result.model_dump(), message=result.message)


@router.post(
    "/vehicles/{vehicle_id}/suspend",
    response_model=dict,
    summary="Suspend vehicle",
    description="""
    Suspend active vehicle listing.
    
    **Admin Functionality:**
    Remove vehicle from platform for violations or fraud.
    
    **Use Cases:**
    - Fraud detected (fake documents, stolen vehicle)
    - User reports indicate problems
    - Duplicate listings
    - Terms of service violation
    - Vehicle already sold elsewhere
    
    **Process:**
    1. Admin identifies violation
    2. Provides suspension reason
    3. Suspends vehicle
    4. Status changes to SUSPENDED
    5. Seller receives notification
    6. Vehicle removed from search
    
    **Interview Explanation:**
    Enforcement mechanism:
    - Quick response to violations
    - Protects buyers from fraud
    - Clear reason provided
    - Can be reversed if resolved
    - Full audit trail
    
    **Frontend Use:**
    ```javascript
    // Suspend vehicle
    POST /admin/vehicles/123/suspend
    {
      "suspension_reason": "Multiple reports of incorrect vehicle information",
      "admin_notes": "Seller claimed 2020 model but RC shows 2018"
    }
    ```
    
    **Effects:**
    - Removed from search immediately
    - Existing views blocked
    - Seller cannot edit
    - Can be unsuspended if resolved
    
    **Difference from Rejection:**
    - Reject: Pre-approval (never went live)
    - Suspend: Post-approval (was live, now removed)
    """
)
async def suspend_vehicle(
    vehicle_id: int,
    request: VehicleSuspendRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    Suspend vehicle listing.
    
    Changes status to SUSPENDED and notifies seller.
    """
    admin_service = AdminService(db)
    result = admin_service.suspend_vehicle(
        vehicle_id=vehicle_id,
        admin_id=admin_user.id,
        suspension_reason=request.suspension_reason,
        admin_notes=request.admin_notes
    )
    
    return success_response(
        data=result.model_dump(),
        message=result.message
    )


# ========================================================================
# DASHBOARD STATISTICS
# ========================================================================

@router.get(
    "/dashboard/stats",
    response_model=dict,
    summary="Get dashboard statistics",
    description="""
    Get comprehensive admin dashboard statistics.
    
    **Admin Functionality:**
    Overview of entire platform in single API call.
    
    **Metrics Included:**
    
    **User Metrics:**
    - total_users: All registered users
    - active_sellers: Active seller accounts
    - active_buyers: Active buyer accounts
    - new_users_today: Registrations today
    
    **Vehicle Metrics:**
    - total_vehicles: All vehicles ever listed
    - active_listings: Currently live listings
    - pending_approval: Awaiting admin review
    - sold_vehicles: Successfully sold
    
    **Financial Metrics:**
    - total_revenue: Lifetime revenue (all completed payments)
    - today_revenue: Revenue today
    - pending_refunds_amount: Outstanding refund liabilities
    
    **Activity Metrics:**
    - pending_documents: Documents awaiting verification
    - pending_refunds: Refund requests awaiting processing
    
    **Interview Explanation:**
    Single API call for entire dashboard:
    - Efficient: All metrics in one request
    - Performance: Uses COUNT and SUM queries
    - Real-time: Fresh data on every load
    - Complete: All key platform metrics
    
    Admin dashboard displays:
    - Platform health at a glance
    - Pending work items (approval queue)
    - Financial overview
    - Growth trends (new users today)
    
    **Frontend Use:**
    ```javascript
    // Load dashboard
    GET /admin/dashboard/stats
    
    // Response:
    {
      "total_users": 1250,
      "active_sellers": 450,
      "active_buyers": 780,
      "new_users_today": 15,
      "total_vehicles": 892,
      "active_listings": 234,
      "pending_approval": 12,  // Work queue
      "sold_vehicles": 156,
      "total_revenue": "₹45,67,890",
      "today_revenue": "₹23,450",
      "pending_refunds_amount": "₹1,20,000",
      "pending_documents": 8,  // Work queue
      "pending_refunds": 3     // Work queue
    }
    
    // Frontend creates cards/widgets for each metric
    // Highlights pending items for admin action
    ```
    
    **Performance Optimization:**
    - Indexed queries (role, status, timestamps)
    - Aggregation functions (COUNT, SUM)
    - Single database connection
    - Cached if needed (Redis)
    
    **Business Value:**
    - Monitor platform growth
    - Track revenue
    - Identify bottlenecks (pending queue)
    - Data-driven decisions
    
    **Future Enhancements:**
    - Trend analysis (weekly/monthly)
    - Comparison with previous periods
    - Revenue breakdown by category
    - User acquisition metrics
    """
)
async def get_dashboard_stats(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    Get admin dashboard statistics.
    
    Returns comprehensive platform metrics.
    """
    admin_service = AdminService(db)
    stats = admin_service.get_dashboard_stats()
    
    return success_response(
        data=stats.model_dump(),
        message="Dashboard statistics retrieved successfully"
    )


# ========================================================================
# DOCUMENT VERIFICATION, PAYMENTS, REFUNDS & AUDIT LOGS
# ========================================================================

@router.get("/documents/pending", response_model=dict, summary="Get pending/suspicious documents")
async def get_pending_documents(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    res = AdminService(db).get_pending_documents(limit=limit, offset=offset)
    return success_response(data=res.model_dump(), message=f"Retrieved {res.total} pending documents")


@router.post("/documents/{document_id}/verify", response_model=dict, summary="Verify or reject document")
async def verify_document_admin(
    document_id: int,
    request: DocumentVerifyRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    res = AdminService(db).verify_document(
        document_id=document_id,
        admin_id=admin_user.id,
        is_verified=request.is_verified,
        admin_notes=request.admin_notes,
    )
    return success_response(data=res.model_dump(), message=res.message)


@router.get("/payments", response_model=dict, summary="Monitor platform payments")
async def get_admin_payments(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    payment_status: str = Query(None),
    transaction_type: str = Query(None),
):
    res = AdminService(db).get_payment_transactions(
        limit=limit, offset=offset, payment_status=payment_status, transaction_type=transaction_type
    )
    return success_response(data=res.model_dump(mode="json"), message=f"Retrieved {res.total} transactions")


@router.get("/refunds/pending", response_model=dict, summary="Get pending refunds")
async def get_pending_refunds(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    res = AdminService(db).get_pending_refunds(limit=limit, offset=offset)
    return success_response(data=res.model_dump(mode="json"), message=f"Retrieved {res.total} pending refunds")


@router.post("/refunds/{refund_id}/process", response_model=dict, summary="Approve or reject refund")
async def process_refund_admin(
    refund_id: int,
    request: RefundProcessRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    res = AdminService(db).process_refund(
        refund_id=refund_id,
        admin_id=admin_user.id,
        action=request.action,
        admin_notes=request.admin_notes,
    )
    return success_response(data=res.model_dump(), message=res.message)


@router.get("/audit-logs", response_model=dict, summary="Get system audit logs")
async def get_audit_logs_admin(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    entity_type: str = Query(None),
    action: str = Query(None),
):
    res = AdminService(db).get_audit_logs(limit=limit, offset=offset, entity_type=entity_type, action=action)
    return success_response(data=res.model_dump(mode="json"), message=f"Retrieved {res.total} audit logs")


# ========================================================================
# SCHEDULER MANAGEMENT
# ========================================================================

@router.get(
    "/scheduler/status",
    summary="Get scheduler status",
    description="""
    Get current status of scheduled jobs (monthly billing, cleanup tasks).
    
    **Admin Functionality:**
    Monitor automated background jobs.
    
    **Returns:**
    - Scheduler running status
    - List of all scheduled jobs
    - Next run time for each job
    - Job trigger details
    
    **Use Cases:**
    - Verify scheduler is running
    - Check when monthly billing will run next
    - Monitor job health
    """
)
async def get_scheduler_status(
    current_user: User = Depends(require_admin)
):
    """
    Get scheduler status and job details.
    
    Shows:
    - Whether scheduler is active
    - All scheduled jobs (monthly_billing, subscription_cleanup, otp_cleanup)
    - Next scheduled run time for each job
    - Timezone configuration
    
    Admin can verify automation is working correctly.
    """
    from app.services.scheduler_service import scheduler_service
    
    status_info = scheduler_service.get_job_status()
    
    return success_response(
        message="Scheduler status retrieved successfully",
        data=status_info
    )


@router.post(
    "/scheduler/jobs/{job_id}/trigger",
    summary="Manually trigger scheduled job",
    description="""
    Manually run a scheduled job outside its normal schedule.
    
    **Admin Functionality:**
    Trigger monthly billing or cleanup jobs on demand.
    
    **Job IDs:**
    - `monthly_billing`: Process monthly charges for all active vehicles
    - `subscription_cleanup`: Deactivate expired subscriptions
    - `otp_cleanup`: Delete expired OTP codes
    
    **Use Cases:**
    - Test scheduler functionality
    - Run billing manually if needed
    - Force cleanup outside normal schedule
    
    **Warning:**
    Use with caution - this will run the actual job with real database changes.
    """
)
async def trigger_scheduled_job(
    job_id: str,
    current_user: User = Depends(require_admin)
):
    """
    Manually trigger a scheduled job.
    
    Useful for:
    - Testing: Run job immediately to verify it works
    - Emergency: Run monthly billing if scheduled run failed
    - Maintenance: Force cleanup before scheduled time
    
    Returns job execution results.
    """
    from app.services.scheduler_service import scheduler_service
    
    # Validate job_id
    valid_jobs = ["monthly_billing", "subscription_cleanup", "otp_cleanup"]
    if job_id not in valid_jobs:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid job_id. Must be one of: {', '.join(valid_jobs)}"
        )
    
    try:
        await scheduler_service.trigger_job_manually(job_id)
        
        return success_response(
            message=f"Job '{job_id}' executed successfully",
            data={"job_id": job_id, "status": "completed"}
        )
    
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Job execution failed: {str(e)}"
        )


# ============================================================================
# OVERSIGHT ENDPOINTS (spec §21): listings, balances/deductions, sold vehicles,
# contact-access purchases and suspicious activity. Read-only, admin-only.
# ============================================================================

def _num(v):
    return float(v) if v is not None else None


def _dt(v):
    return v.isoformat() if v is not None else None


@router.get("/vehicles", response_model=dict, summary="List all vehicle listings (any status)")
async def list_all_vehicles_admin(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    listing_status: str = Query(None, description="Filter by status, e.g. ACTIVE, EXPIRED, SOLD"),
    seller_id: int = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    from app.models.vehicle import Vehicle
    q = db.query(Vehicle)
    if listing_status:
        q = q.filter(Vehicle.listing_status == listing_status.upper())
    if seller_id:
        q = q.filter(Vehicle.seller_id == seller_id)
    total = q.count()
    rows = q.order_by(Vehicle.created_at.desc()).offset(offset).limit(limit).all()
    items = [{
        "id": v.id, "seller_id": v.seller_id, "brand": v.brand, "model": v.model, "variant": v.variant,
        "manufacturing_year": v.manufacturing_year, "selling_price": _num(v.selling_price),
        "location": v.location, "listing_status": getattr(v.listing_status, "value", v.listing_status),
        "created_at": _dt(v.created_at), "activated_at": _dt(v.activated_at), "sold_at": _dt(v.sold_at),
    } for v in rows]
    return success_response(data={"total": total, "vehicles": items}, message=f"Retrieved {total} vehicles")


@router.get("/seller-balances", response_model=dict, summary="Seller advance balances and monthly deductions")
async def list_seller_balances_admin(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    low_balance_only: bool = Query(False, description="Only balances below one monthly charge"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    from app.models.financial import SellerBalance, MonthlyCharge
    from app.models.vehicle import Vehicle
    from app.core.config import settings as _s
    q = db.query(SellerBalance, Vehicle).join(Vehicle, Vehicle.id == SellerBalance.vehicle_id)
    rows = q.order_by(SellerBalance.remaining_balance.asc()).all()
    items = []
    for bal, v in rows:
        monthly = float(v.selling_price) * _s.MONTHLY_CHARGE_PERCENTAGE / 100
        if low_balance_only and float(bal.remaining_balance) >= monthly:
            continue
        charges = (db.query(MonthlyCharge).filter(MonthlyCharge.vehicle_id == v.id)
                   .order_by(MonthlyCharge.deducted_at.desc()).all())
        items.append({
            "vehicle_id": v.id, "seller_id": bal.seller_id,
            "listing_status": getattr(v.listing_status, "value", v.listing_status),
            "initial_advance": _num(bal.initial_advance), "total_deductions": _num(bal.total_deductions),
            "remaining_balance": _num(bal.remaining_balance), "monthly_charge": round(monthly, 2),
            "deductions": [{"month": c.charge_month, "year": c.charge_year, "amount": _num(c.charge_amount),
                            "status": c.payment_status, "deducted_at": _dt(c.deducted_at)} for c in charges],
        })
    total = len(items)
    return success_response(data={"total": total, "balances": items[offset:offset + limit]},
                            message=f"Retrieved {total} seller balances")


@router.get("/sold-vehicles", response_model=dict, summary="Review sold vehicles, closing charges and refunds")
async def list_sold_vehicles_admin(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    refund_status: str = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    from app.models.sold_vehicle import SoldVehicle
    q = db.query(SoldVehicle)
    if refund_status:
        q = q.filter(SoldVehicle.refund_status == refund_status.upper())
    total = q.count()
    rows = q.order_by(SoldVehicle.created_at.desc()).offset(offset).limit(limit).all()
    items = [{
        "id": s.id, "vehicle_id": s.vehicle_id, "seller_id": s.seller_id,
        "selling_price": _num(s.selling_price), "original_advance": _num(s.original_advance),
        "total_monthly_deductions": _num(s.total_monthly_deductions),
        "closing_charge_percentage": s.closing_charge_percentage,
        "closing_charge_amount": _num(s.closing_charge_amount), "refund_amount": _num(s.refund_amount),
        "refund_status": getattr(s.refund_status, "value", s.refund_status), "sold_date": _dt(s.sold_date),
    } for s in rows]
    return success_response(data={"total": total, "sold_vehicles": items}, message=f"Retrieved {total} sold vehicles")


@router.get("/contact-access", response_model=dict, summary="Monitor buyer contact-access purchases")
async def list_contact_access_admin(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    active_only: bool = Query(False),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    from datetime import datetime as _dtm
    from app.models.subscription import BuyerSubscription, UnlockedContact
    q = db.query(BuyerSubscription)
    if active_only:
        q = q.filter(BuyerSubscription.end_date > _dtm.utcnow())
    total = q.count()
    rows = q.order_by(BuyerSubscription.created_at.desc()).offset(offset).limit(limit).all()
    now = _dtm.utcnow()
    items = []
    for sub in rows:
        unlocked = db.query(UnlockedContact).filter(UnlockedContact.buyer_subscription_id == sub.id).all()
        items.append({
            "subscription_id": sub.id, "buyer_id": sub.buyer_id, "amount": _num(sub.subscription_amount),
            "start_date": _dt(sub.start_date), "end_date": _dt(sub.end_date), "is_active": sub.end_date > now,
            "max_contacts": sub.max_contacts, "used_contacts": sub.used_contacts,
            "unique_sellers_unlocked": len({u.seller_id for u in unlocked}),
            "unlocks": [{"seller_id": u.seller_id, "vehicle_id": u.vehicle_id, "unlocked_at": _dt(u.unlocked_at)}
                        for u in unlocked],
        })
    return success_response(data={"total": total, "subscriptions": items}, message=f"Retrieved {total} contact-access purchases")


@router.get("/suspicious-activity", response_model=dict, summary="Review suspicious activity signals")
async def list_suspicious_activity_admin(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
):
    """Aggregates signals for manual review: AI document checks flagged suspicious/
    mismatched, failed or amount-mismatched payments, failed refunds, and buyers who
    exhausted their contact quota (possible scraping)."""
    import json as _json
    from app.models.document import DocumentVerification
    from app.models.payment import PaymentTransaction, TransactionStatus
    from app.models.sold_vehicle import Refund, RefundStatus
    from app.models.subscription import BuyerSubscription

    signals = []
    for dv in db.query(DocumentVerification).order_by(DocumentVerification.processed_at.desc()).limit(500):
        try:
            issues = _json.loads(dv.issues_found or "[]")
        except ValueError:
            issues = []
        flagged = [i for i in issues if isinstance(i, dict)
                   and (i.get("issue_type") in ("suspicious", "mismatch") or i.get("severity") == "high")]
        if flagged:
            signals.append({"type": "DOCUMENT_FLAGGED", "severity": "high", "vehicle_id": dv.vehicle_id,
                            "document_id": dv.vehicle_document_id, "at": _dt(dv.processed_at),
                            "details": [i.get("description") for i in flagged][:5]})
    for tx in (db.query(PaymentTransaction).filter(PaymentTransaction.payment_status == TransactionStatus.FAILED)
               .order_by(PaymentTransaction.created_at.desc()).limit(200)):
        reason = tx.failure_reason or "Payment failed"
        signals.append({"type": "PAYMENT_FAILED", "severity": "high" if "mismatch" in reason.lower() else "medium",
                        "user_id": tx.user_id, "transaction_id": tx.id, "order_id": tx.gateway_order_id,
                        "at": _dt(tx.created_at), "details": [reason]})
    for rf in db.query(Refund).filter(Refund.refund_status == RefundStatus.FAILED).limit(200):
        signals.append({"type": "REFUND_FAILED", "severity": "medium", "refund_id": rf.id,
                        "seller_id": rf.seller_id, "at": _dt(rf.initiated_at), "details": [rf.failure_reason]})
    for sub in db.query(BuyerSubscription).filter(BuyerSubscription.used_contacts >= BuyerSubscription.max_contacts).limit(200):
        signals.append({"type": "CONTACT_QUOTA_EXHAUSTED", "severity": "low", "buyer_id": sub.buyer_id,
                        "subscription_id": sub.id, "at": _dt(sub.created_at),
                        "details": [f"{sub.used_contacts}/{sub.max_contacts} contacts used"]})
    signals.sort(key=lambda s: s.get("at") or "", reverse=True)
    return success_response(data={"total": len(signals), "signals": signals[:limit]},
                            message=f"Found {len(signals)} suspicious activity signals")
