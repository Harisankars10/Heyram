"""
Notifications Router

Handles user notification management endpoints.
"""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_user
from app.models.user import User
from app.services.notification_service import NotificationService
from app.schemas.notification import (
    NotificationListResponse,
    MarkAsReadResponse,
    MarkAllAsReadResponse,
    DeleteNotificationResponse
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get(
    "/",
    response_model=NotificationListResponse,
    summary="Get user notifications",
    description="""
    Get user's notifications with pagination and filtering.
    
    **Features:**
    - Paginated results (limit/offset)
    - Filter by unread only
    - Sorted by most recent first
    - Includes unread count for badge display
    
    **Pagination:**
    - Default limit: 50 notifications
    - Max limit: 100 notifications
    - Use offset for pagination
    
    **Unread Count:**
    - Shows total unread notifications
    - Used for notification badge: "🔔 (3)"
    - Updates when notifications marked as read
    
    **Response:**
    - total: Total notifications count
    - unread_count: Count of unread notifications
    - notifications: List of notification objects
    
    **Authorization:** Any authenticated user
    
    **Interview Explanation:**
    Frontend usage:
    1. Initial load: GET /notifications?limit=20
    2. Load more: GET /notifications?limit=20&offset=20
    3. Unread only: GET /notifications?unread_only=true
    4. Badge update: Check unread_count in response
    
    Polling strategy:
    - Poll every 30 seconds for new notifications
    - Or use WebSocket for real-time (future)
    
    Performance:
    - Database indexes on user_id, is_read, sent_at
    - Fast queries even with thousands of notifications
    - Lightweight response (only needed fields)
    """,
)
async def get_notifications(
    limit: int = Query(50, ge=1, le=100, description="Max notifications to return"),
    offset: int = Query(0, ge=0, description="Number of notifications to skip"),
    unread_only: bool = Query(False, description="If true, return only unread notifications"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Get user's notifications.
    
    Args:
        limit: Max notifications (1-100, default 50)
        offset: Pagination offset (default 0)
        unread_only: Filter unread only (default False)
        current_user: Authenticated user
        db: Database session
    
    Returns:
        Paginated notification list with unread count
    """
    service = NotificationService(db)
    return await service.get_user_notifications(
        user_id=current_user.id,
        limit=limit,
        offset=offset,
        unread_only=unread_only
    )


@router.put(
    "/{notification_id}/read",
    response_model=MarkAsReadResponse,
    summary="Mark notification as read",
    description="""
    Mark a single notification as read.
    
    **Workflow:**
    1. User clicks on notification in UI
    2. Frontend calls this endpoint
    3. Backend marks notification as read
    4. Updates is_read = True, read_at = current timestamp
    5. Returns success response
    
    **Security:**
    - Verifies notification belongs to current user
    - 403 Forbidden if not owner
    - 404 Not Found if notification doesn't exist
    
    **Authorization:** Any authenticated user (must own notification)
    
    **Interview Explanation:**
    Use case:
    - User clicks notification
    - Notification UI changes from bold to normal
    - Unread count badge decrements
    - read_at timestamp set for analytics
    
    Idempotency:
    - Calling multiple times is safe
    - Already-read notification remains read
    - No error if already read
    
    Frontend implementation:
    ```javascript
    async function handleNotificationClick(notificationId) {
        // Mark as read
        await markAsRead(notificationId);
        
        // Navigate to relevant page
        navigate(`/vehicles/${vehicleId}`);
        
        // Update unread count
        updateUnreadCount();
    }
    ```
    """,
)
async def mark_notification_as_read(
    notification_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Mark notification as read.
    
    Args:
        notification_id: Notification ID
        current_user: Authenticated user
        db: Database session
    
    Returns:
        Success response
    
    Raises:
        404: Notification not found
        403: Notification doesn't belong to user
    """
    service = NotificationService(db)
    return await service.mark_as_read(
        notification_id=notification_id,
        user_id=current_user.id
    )


@router.put(
    "/read-all",
    response_model=MarkAllAsReadResponse,
    summary="Mark all notifications as read",
    description="""
    Mark all user's notifications as read in bulk.
    
    **Workflow:**
    1. User clicks "Mark all as read" button
    2. Backend finds all unread notifications
    3. Updates all to is_read = True
    4. Sets read_at = current timestamp
    5. Returns count of marked notifications
    
    **Performance:**
    - Single database transaction
    - Efficient bulk update
    - Works even with hundreds of notifications
    
    **Response:**
    - success: true if operation succeeded
    - message: Human-readable message
    - marked_count: Number of notifications marked
    
    **Authorization:** Any authenticated user
    
    **Interview Explanation:**
    Common UX pattern:
    - Inbox-style "Mark all as read" button
    - Clears notification badge to 0
    - User can still view notification history
    
    Implementation:
    ```python
    # Finds all unread notifications
    unread = db.query(Notification).filter(
        user_id=user_id,
        is_read=False
    ).all()
    
    # Marks all as read
    for notification in unread:
        notification.is_read = True
        notification.read_at = datetime.utcnow()
    
    db.commit()
    ```
    
    Single transaction ensures:
    - All-or-nothing (atomic)
    - Consistent state
    - No partial updates
    
    Use case:
    - User has many unread notifications
    - Doesn't want to click each one
    - Quick way to clear badge
    """,
)
async def mark_all_notifications_as_read(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Mark all user's notifications as read.
    
    Args:
        current_user: Authenticated user
        db: Database session
    
    Returns:
        Response with count of marked notifications
    """
    service = NotificationService(db)
    return await service.mark_all_as_read(user_id=current_user.id)


@router.delete(
    "/{notification_id}",
    response_model=DeleteNotificationResponse,
    summary="Delete notification",
    description="""
    Delete a notification permanently.
    
    **Deletion Type:** Hard delete (permanent removal)
    
    **Workflow:**
    1. User clicks delete button on notification
    2. Frontend shows confirmation dialog (optional)
    3. Backend verifies ownership
    4. Deletes notification from database
    5. Returns success response
    
    **Security:**
    - Verifies notification belongs to current user
    - 403 Forbidden if not owner
    - 404 Not Found if notification doesn't exist
    
    **Important:** This is permanent and cannot be undone
    
    **Authorization:** Any authenticated user (must own notification)
    
    **Interview Explanation:**
    Hard delete vs Soft delete:
    
    **Hard Delete (Current):**
    - Removes record from database
    - Permanent, cannot recover
    - Cleaner database
    - Simpler implementation
    
    **Soft Delete (Alternative):**
    - Sets deleted=True flag
    - Can be recovered
    - Audit trail maintained
    - More complex queries
    
    Why hard delete for notifications?
    - Notifications are not critical data
    - User expects deletion to be permanent
    - Reduces database size
    - Simpler architecture
    
    Use case:
    - User clears old notifications
    - Removes clutter from notification list
    - Frees up UI space
    
    Frontend implementation:
    ```javascript
    async function deleteNotification(id) {
        if (confirm('Delete this notification?')) {
            await api.delete(`/notifications/${id}`);
            // Remove from UI
            removeNotificationFromList(id);
        }
    }
    ```
    
    Batch deletion:
    - Currently: Delete one at a time
    - Future: Add batch delete endpoint
    - DELETE /notifications/batch with list of IDs
    """,
)
async def delete_notification(
    notification_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Delete notification.
    
    Args:
        notification_id: Notification ID
        current_user: Authenticated user
        db: Database session
    
    Returns:
        Success response
    
    Raises:
        404: Notification not found
        403: Notification doesn't belong to user
    """
    service = NotificationService(db)
    return await service.delete_notification(
        notification_id=notification_id,
        user_id=current_user.id
    )


@router.get(
    "/unread/count",
    response_model=int,
    summary="Get unread notification count",
    description="""
    Get count of unread notifications for badge display.
    
    **Response:** Integer count of unread notifications
    
    **Purpose:**
    - Display notification badge: "🔔 (3)"
    - Quick, lightweight query
    - Poll regularly for updates
    
    **Polling Strategy:**
    - Poll every 30 seconds
    - Update badge if count changes
    - Minimal server load
    
    **Performance:**
    - Database: COUNT(*) query with WHERE clause
    - Indexed on user_id and is_read
    - Very fast (< 10ms)
    - No data loaded, just count
    
    **Authorization:** Any authenticated user
    
    **Interview Explanation:**
    Frontend implementation:
    ```javascript
    // Initial load
    const count = await getUnreadCount();
    updateBadge(count);
    
    // Poll every 30 seconds
    setInterval(async () => {
        const count = await getUnreadCount();
        updateBadge(count);
    }, 30000);
    ```
    
    Alternative: WebSocket
    - Real-time updates
    - Push notifications
    - More complex
    - Future enhancement
    
    Current polling approach:
    - Simple
    - Reliable
    - Works everywhere
    - Good enough for MVP
    
    Optimization:
    - Cache count in Redis
    - Invalidate on notification events
    - Reduce database queries
    - Future enhancement
    
    Use case:
    - User sees "🔔 (5)" in header
    - Knows they have 5 unread notifications
    - Clicks to view notifications
    """,
)
async def get_unread_count(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Get count of unread notifications.
    
    Args:
        current_user: Authenticated user
        db: Database session
    
    Returns:
        Integer count of unread notifications
    """
    service = NotificationService(db)
    return await service.get_unread_count(user_id=current_user.id)


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 12 - NOTIFICATION ROUTER: API DESIGN

1. GET /notifications - List Notifications
   Features:
   - Pagination (limit/offset)
   - Filter (unread_only)
   - Sorted by recent
   - Includes unread count
   
   Why paginate?
   - Performance (don't load all)
   - User experience (infinite scroll)
   - Bandwidth (smaller responses)

2. PUT /{id}/read - Mark Single as Read
   Why PUT not POST?
   - Idempotent operation
   - Multiple calls = same result
   - RESTful convention
   
   POST: Creates new resource
   PUT: Updates existing resource

3. PUT /read-all - Mark All as Read
   Why separate endpoint?
   - Common UX pattern
   - Single operation vs many
   - Efficient bulk update
   
   Alternative: Loop PUT /{id}/read
   Current: Single bulk operation

4. DELETE /{id} - Delete Notification
   Why DELETE not POST?
   - RESTful convention
   - Clear intent
   - Standard HTTP method
   
   Idempotent: Yes
   - Delete twice = same result
   - 404 on second call

5. GET /unread/count - Badge Count
   Separate endpoint for:
   - Lightweight query
   - Frequent polling
   - Minimal response
   
   Alternative: Include in GET /notifications
   Current: Separate for polling efficiency

6. Authorization Pattern:
   All endpoints: get_current_active_user
   
   Ensures:
   - User is authenticated
   - User is active (not suspended)
   - User owns notifications
   
   Service layer double-checks ownership.

7. Query Parameters:
   FastAPI Query with validation:
   - limit: ge=1, le=100
   - offset: ge=0
   - unread_only: bool
   
   Prevents invalid input:
   - limit=0: Invalid
   - limit=1000: Capped at 100
   - offset=-5: Invalid

8. Response Models:
   Every endpoint has specific response:
   - NotificationListResponse
   - MarkAsReadResponse
   - MarkAllAsReadResponse
   - DeleteNotificationResponse
   
   Clear API contracts, type-safe.

9. Status Codes:
   - 200 OK: Successful operations
   - 404 Not Found: Notification doesn't exist
   - 403 Forbidden: Not owner
   
   RESTful conventions.

10. OpenAPI Documentation:
    Comprehensive docstrings:
    - summary: Short description
    - description: Detailed explanation
    - Interview explanations
    - Use cases
    - Code examples
    
    Self-documenting API.

11. Polling vs WebSocket:
    Current: Polling every 30 seconds
    - Simple
    - Reliable
    - Works everywhere
    
    Future: WebSocket
    - Real-time
    - Push updates
    - More complex
    
    Polling is good enough for MVP.

12. Frontend Integration:
    Example flow:
    1. Load notifications on page load
    2. Poll unread count every 30s
    3. User clicks notification → mark as read
    4. User clicks "Mark all" → mark all as read
    5. User deletes notification → remove from UI

13. Badge Update Logic:
    Frontend:
    ```javascript
    function updateBadge(count) {
        const badge = document.querySelector('.notification-badge');
        badge.textContent = count;
        badge.style.display = count > 0 ? 'block' : 'none';
    }
    ```
    
    Shows/hides badge based on count.

14. Notification Metadata Usage:
    Frontend can parse metadata:
    ```javascript
    const metadata = JSON.parse(notification.notification_metadata);
    const vehicleId = metadata.vehicle_id;
    
    // Create clickable link
    <a href={`/vehicles/${vehicleId}`}>
        {notification.message}
    </a>
    ```
    
    Rich, interactive notifications.

15. Error Handling:
    Service layer throws HTTPException:
    - FastAPI automatically formats
    - Consistent error responses
    - Clear error messages
    
    Frontend can display errors appropriately.

16. Performance Considerations:
    - Database indexes on user_id, is_read, sent_at
    - Pagination limits large queries
    - COUNT query optimized
    - No N+1 queries
    
    Fast even with thousands of notifications.
"""
