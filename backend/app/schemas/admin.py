"""
Admin Management Schemas

Handles administrative operations for platform management.
"""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, Field

from app.models.vehicle import ListingStatus


# ============================================================================
# USER MANAGEMENT SCHEMAS
# ============================================================================

class UserListItem(BaseModel):
    """
    User item in admin list.
    
    Interview Explanation:
    - Lightweight user info for admin dashboard
    - Shows key metrics and status
    - Includes role for quick filtering
    """
    id: int
    email: str
    role: str
    is_active: bool
    created_at: datetime
    
    # Profile info (if exists)
    full_name: Optional[str] = None
    phone: Optional[str] = None
    
    class Config:
        from_attributes = True


class UserListResponse(BaseModel):
    """List of users with pagination."""
    total: int
    users: List[UserListItem]
    
    class Config:
        from_attributes = True


class UserStatusUpdateRequest(BaseModel):
    """Request to update user status."""
    is_active: bool
    reason: Optional[str] = Field(None, description="Reason for status change")
    
    class Config:
        json_schema_extra = {
            "example": {
                "is_active": False,
                "reason": "Suspicious activity detected"
            }
        }


class UserStatusUpdateResponse(BaseModel):
    """Response after updating user status."""
    success: bool
    message: str
    user_id: int
    new_status: bool
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "User status updated successfully",
                "user_id": 123,
                "new_status": False
            }
        }


# ============================================================================
# VEHICLE MANAGEMENT SCHEMAS
# ============================================================================

class PendingVehicleItem(BaseModel):
    """
    Vehicle pending approval.
    
    Interview Explanation:
    - Shows vehicles waiting for admin review
    - Includes seller info for context
    - Shows submission date
    """
    id: int
    seller_id: int
    seller_name: str
    seller_email: str
    
    # Vehicle info
    brand: str
    model: str
    variant: Optional[str]
    manufacturing_year: int
    price: Decimal
    kilometers_driven: int
    
    # Status
    status: ListingStatus
    submitted_at: datetime
    
    # Counts
    image_count: int
    document_count: int
    
    class Config:
        from_attributes = True


class PendingVehiclesResponse(BaseModel):
    """List of pending vehicles."""
    total: int
    vehicles: List[PendingVehicleItem]
    
    class Config:
        from_attributes = True


class VehicleApproveRequest(BaseModel):
    """Request to approve vehicle."""
    admin_notes: Optional[str] = Field(None, description="Admin notes for approval")
    
    class Config:
        json_schema_extra = {
            "example": {
                "admin_notes": "All documents verified. Listing looks good."
            }
        }


class VehicleRejectRequest(BaseModel):
    """Request to reject vehicle."""
    rejection_reason: str = Field(..., description="Reason for rejection")
    admin_notes: Optional[str] = Field(None, description="Additional admin notes")
    
    class Config:
        json_schema_extra = {
            "example": {
                "rejection_reason": "Invalid documents provided",
                "admin_notes": "RC book appears to be fake."
            }
        }


class VehicleSuspendRequest(BaseModel):
    """Request to suspend vehicle."""
    suspension_reason: str = Field(..., description="Reason for suspension")
    admin_notes: Optional[str] = Field(None, description="Additional admin notes")
    
    class Config:
        json_schema_extra = {
            "example": {
                "suspension_reason": "Fraudulent listing reported",
                "admin_notes": "Multiple users reported suspicious activity."
            }
        }


class VehicleActionResponse(BaseModel):
    """Response after vehicle action."""
    success: bool
    message: str
    vehicle_id: int
    new_status: ListingStatus
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "Vehicle approved successfully",
                "vehicle_id": 456,
                "new_status": "ACTIVE"
            }
        }


# ============================================================================
# DOCUMENT VERIFICATION SCHEMAS
# ============================================================================

class PendingDocumentItem(BaseModel):
    """
    Document pending verification.
    
    Interview Explanation:
    - Shows documents waiting for admin review
    - Includes vehicle and seller context
    - AI verification results (if available)
    """
    id: int
    vehicle_id: int
    seller_id: int
    seller_name: str
    
    # Document info
    document_type: str
    document_url: str
    upload_date: datetime
    
    # AI verification (if available)
    ai_verified: Optional[bool] = None
    ai_confidence: Optional[Decimal] = None
    ai_issues: Optional[List[str]] = None
    
    class Config:
        from_attributes = True


class PendingDocumentsResponse(BaseModel):
    """List of pending documents."""
    total: int
    documents: List[PendingDocumentItem]
    
    class Config:
        from_attributes = True


class DocumentVerifyRequest(BaseModel):
    """Request to verify document."""
    is_verified: bool
    admin_notes: Optional[str] = Field(None, description="Admin verification notes")
    
    class Config:
        json_schema_extra = {
            "example": {
                "is_verified": True,
                "admin_notes": "RC book verified with government database."
            }
        }


class DocumentVerifyResponse(BaseModel):
    """Response after document verification."""
    success: bool
    message: str
    document_id: int
    is_verified: bool
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "Document verified successfully",
                "document_id": 789,
                "is_verified": True
            }
        }


# ============================================================================
# PAYMENT MONITORING SCHEMAS
# ============================================================================

class PaymentTransactionItem(BaseModel):
    """
    Payment transaction for admin monitoring.
    
    Interview Explanation:
    - Shows all payment transactions
    - Includes user and vehicle context
    - Shows payment status
    """
    id: int
    user_id: int
    user_email: str
    vehicle_id: Optional[int]
    
    # Payment info
    payment_type: str
    amount: Decimal
    payment_status: str
    gateway_payment_id: Optional[str]
    
    # Dates
    created_at: datetime
    completed_at: Optional[datetime]
    
    class Config:
        from_attributes = True


class PaymentTransactionsResponse(BaseModel):
    """List of payment transactions."""
    total: int
    total_amount: Decimal
    transactions: List[PaymentTransactionItem]
    
    class Config:
        from_attributes = True


# ============================================================================
# REFUND MANAGEMENT SCHEMAS
# ============================================================================

class PendingRefundItem(BaseModel):
    """
    Refund pending admin review.
    
    Interview Explanation:
    - Shows refunds waiting for processing
    - Includes seller and vehicle context
    - Shows refund amount and status
    """
    id: int
    seller_id: int
    seller_name: str
    seller_email: str
    vehicle_id: int
    vehicle_title: str
    
    # Refund info
    refund_amount: Decimal
    refund_status: str
    gateway_refund_id: Optional[str]
    
    # Dates
    initiated_at: datetime
    
    class Config:
        from_attributes = True


class PendingRefundsResponse(BaseModel):
    """List of pending refunds."""
    total: int
    total_amount: Decimal
    refunds: List[PendingRefundItem]
    
    class Config:
        from_attributes = True


class RefundProcessRequest(BaseModel):
    """Request to process refund."""
    action: str = Field(..., description="Action: 'approve' or 'reject'")
    admin_notes: Optional[str] = Field(None, description="Admin notes")
    
    class Config:
        json_schema_extra = {
            "example": {
                "action": "approve",
                "admin_notes": "Refund verified. All calculations correct."
            }
        }


class RefundProcessResponse(BaseModel):
    """Response after processing refund."""
    success: bool
    message: str
    refund_id: int
    action_taken: str
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "Refund approved and processed",
                "refund_id": 123,
                "action_taken": "approve"
            }
        }


# ============================================================================
# AUDIT LOG SCHEMAS
# ============================================================================

class AuditLogItem(BaseModel):
    """
    Audit log entry.
    
    Interview Explanation:
    - Tracks all important actions
    - Shows who did what, when
    - Critical for compliance and security
    """
    id: int
    user_id: Optional[int]
    user_email: Optional[str]
    
    # Action details
    action: str
    entity_type: Optional[str]
    entity_id: Optional[int]
    
    # Changes
    old_value: Optional[str]
    new_value: Optional[str]
    
    # Metadata
    ip_address: Optional[str]
    user_agent: Optional[str]
    
    # Timestamp
    created_at: datetime
    
    class Config:
        from_attributes = True


class AuditLogsResponse(BaseModel):
    """List of audit logs."""
    total: int
    logs: List[AuditLogItem]
    
    class Config:
        from_attributes = True


# ============================================================================
# DASHBOARD STATISTICS SCHEMAS
# ============================================================================

class DashboardStats(BaseModel):
    """
    Admin dashboard statistics.
    
    Interview Explanation:
    - Overview of platform activity
    - Key metrics for monitoring
    - Quick health check
    """
    # Users
    total_users: int
    active_sellers: int
    active_buyers: int
    new_users_today: int
    
    # Vehicles
    total_vehicles: int
    active_listings: int
    pending_approval: int
    sold_vehicles: int
    
    # Financial
    total_revenue: Decimal
    pending_refunds_amount: Decimal
    today_revenue: Decimal
    
    # Activity
    pending_documents: int
    pending_refunds: int
    
    class Config:
        json_schema_extra = {
            "example": {
                "total_users": 1250,
                "active_sellers": 450,
                "active_buyers": 800,
                "new_users_today": 15,
                "total_vehicles": 3200,
                "active_listings": 1450,
                "pending_approval": 25,
                "sold_vehicles": 850,
                "total_revenue": 15750000,
                "pending_refunds_amount": 450000,
                "today_revenue": 125000,
                "pending_documents": 12,
                "pending_refunds": 8
            }
        }


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 12 - ADMIN SCHEMAS: DESIGN PATTERNS

1. Admin vs User Schemas:
   Admin schemas show MORE information:
   - User email (privacy)
   - Financial details
   - Internal notes
   - System metadata
   
   User schemas: Limited to what user should see
   Admin schemas: Full platform visibility

2. Lightweight List Items:
   UserListItem, PendingVehicleItem, etc.
   
   Why lightweight?
   - Admin views many records
   - Don't need full details
   - Fast queries
   - Better UX (faster page load)
   
   Pattern:
   - List: Lightweight
   - Detail: Full info

3. Action Request/Response Pattern:
   Every action has:
   - Request schema (what admin provides)
   - Response schema (what system returns)
   
   Example:
   - VehicleApproveRequest → VehicleActionResponse
   - RefundProcessRequest → RefundProcessResponse
   
   Clear API contracts.

4. Reason Fields:
   Many actions require reason:
   - rejection_reason
   - suspension_reason
   - admin_notes
   
   Why?
   - Transparency
   - Audit trail
   - User communication
   - Legal compliance
   
   Some required, some optional.

5. Statistics Schema:
   DashboardStats for admin overview:
   - User counts
   - Vehicle counts
   - Financial totals
   - Pending items
   
   Single API call gets all metrics.
   Dashboard loads fast.

6. Pagination in List Responses:
   All list responses include:
   - total: Total count
   - items: Paginated list
   
   Admin can:
   - See total count
   - Load pages incrementally
   - Better performance

7. Timestamps:
   Every schema includes relevant timestamps:
   - created_at
   - submitted_at
   - initiated_at
   
   Admin needs to know:
   - When things happened
   - How long items pending
   - SLA tracking

8. User Context in Items:
   Many schemas include user info:
   - seller_name
   - seller_email
   - user_email
   
   Why?
   - Admin needs context
   - Contact user if needed
   - No extra API calls

9. Status Fields:
   Show current status:
   - is_active (users)
   - status (vehicles)
   - refund_status (refunds)
   - payment_status (payments)
   
   Admin can filter and sort by status.

10. AI Results in Documents:
    PendingDocumentItem includes:
    - ai_verified
    - ai_confidence
    - ai_issues
    
    Admin can:
    - See AI opinion
    - Make informed decision
    - Override if needed

11. Gateway IDs:
    Include payment gateway IDs:
    - gateway_payment_id
    - gateway_refund_id
    
    Admin can:
    - Look up in gateway dashboard
    - Verify transactions
    - Troubleshoot issues

12. Counts in Responses:
    Many responses include counts:
    - image_count
    - document_count
    - total_amount
    
    Quick overview without extra queries.

13. Action Field in Requests:
    RefundProcessRequest has action field:
    - "approve"
    - "reject"
    
    Single endpoint, multiple actions.
    Simpler API design.

14. Admin Notes:
    Optional admin_notes field:
    - Internal documentation
    - Not shown to users
    - Audit trail
    - Team communication

15. from_attributes = True:
    All schemas support ORM mode:
    
    admin_item = UserListItem.model_validate(user)
    
    Direct conversion from SQLAlchemy models.
"""
