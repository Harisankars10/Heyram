"""
Notification and Audit Log Models

System notifications and audit trail for all important actions.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Boolean, Text, Enum as SQLEnum
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class NotificationType(str, enum.Enum):
    """Types of notifications sent to users."""
    ACCOUNT = "ACCOUNT"
    VEHICLE = "VEHICLE"
    PAYMENT = "PAYMENT"
    SUBSCRIPTION = "SUBSCRIPTION"
    REFUND = "REFUND"
    ADMIN = "ADMIN"
    SYSTEM = "SYSTEM"


class Notification(Base):
    """
    User notifications.
    
    Notifications sent to users for important events:
    - Vehicle submission, approval, rejection
    - Payment success/failure
    - Monthly charge deduction
    - Balance warnings
    - Subscription activation/expiry
    - Refund status
    - Admin actions
    
    Relationships:
    - ONE user
    """
    
    __tablename__ = "notifications"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Key to User
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Notification Information
    notification_type = Column(SQLEnum(NotificationType), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    
    # Status
    is_read = Column(Boolean, default=False, nullable=False, index=True)
    
    # Metadata (JSON string for additional data)
    notification_metadata = Column(Text, nullable=True)  # Renamed from metadata to avoid SQLAlchemy conflict
    
    # Timestamps
    sent_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    read_at = Column(DateTime, nullable=True)
    
    # Relationships
    user = relationship("User", back_populates="notifications")
    
    def __repr__(self):
        return f"<Notification(id={self.id}, user_id={self.user_id}, title='{self.title}', read={self.is_read})>"


class AuditLog(Base):
    """
    System audit log.
    
    Records all important actions for security and compliance:
    - User logins
    - Profile changes
    - Vehicle submissions
    - Admin actions
    - Payment transactions
    - Status changes
    
    Tracks:
    - WHO: user_id
    - WHAT: action
    - WHEN: created_at
    - WHERE: entity_type, entity_id
    - HOW: old_value → new_value
    - FROM: ip_address, user_agent
    
    Relationships:
    - ONE user (who performed action)
    """
    
    __tablename__ = "audit_logs"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Key to User (who performed action)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    
    # Action Information
    action = Column(String(100), nullable=False, index=True)  # e.g., "CREATE_VEHICLE", "APPROVE_LISTING"
    entity_type = Column(String(50), nullable=True, index=True)  # e.g., "VEHICLE", "USER", "PAYMENT"
    entity_id = Column(Integer, nullable=True, index=True)  # ID of affected entity
    
    # Change Tracking (JSON strings)
    old_value = Column(Text, nullable=True)  # JSON: state before action
    new_value = Column(Text, nullable=True)  # JSON: state after action
    
    # Request Information
    ip_address = Column(String(45), nullable=True)  # IPv4 or IPv6
    user_agent = Column(String(500), nullable=True)
    
    # Timestamp
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    
    # Relationships
    user = relationship("User", back_populates="audit_logs")
    
    def __repr__(self):
        return f"<AuditLog(id={self.id}, user_id={self.user_id}, action='{self.action}', entity='{self.entity_type}:{self.entity_id}')>"


# Interview Explanation:
# ---------------------
# 
# Notification System:
# 
# 1. Example Notifications:
#    - "Your vehicle listing has been approved"
#    - "Payment of ₹1,00,000 received successfully"
#    - "Your listing will expire in 7 days (balance: ₹5,000)"
#    - "Contact subscription activated - 5 contacts available"
#    - "Refund of ₹47,000 processed successfully"
# 
# 2. Notification Flow:
#    Event happens → Create notification record → Send email (optional)
#    
#    Example code:
#    def notify_user(user_id, type, title, message):
#        notification = Notification(
#            user_id=user_id,
#            notification_type=type,
#            title=title,
#            message=message
#        )
#        db.add(notification)
#        db.commit()
#        
#        # Optionally send email
#        if user_has_email_enabled(user_id):
#            send_email(user.email, title, message)
# 
# 3. Metadata Field:
#    Store additional context as JSON:
#    {
#        "vehicle_id": 123,
#        "action_url": "/vehicles/123",
#        "amount": 100000,
#        "reference": "ORD123456"
#    }
#    
#    Frontend can:
#    - Create clickable links
#    - Show relevant icons
#    - Provide context
# 
# 4. Read/Unread Tracking:
#    - is_read: Boolean flag
#    - read_at: Timestamp when marked read
#    
#    UI can show:
#    - Badge with unread count
#    - Different styling for unread
#    - Mark all as read button
# 
# Audit Log System:
# 
# 1. Example Audit Entries:
#    Action: "LOGIN"
#    User: 123
#    IP: "192.168.1.1"
#    Time: 2026-12-08 15:30:00
#    
#    Action: "UPDATE_VEHICLE"
#    User: 456
#    Entity: VEHICLE:789
#    Old: {"selling_price": 900000}
#    New: {"selling_price": 850000}
#    
#    Action: "APPROVE_LISTING"
#    User: 1 (admin)
#    Entity: VEHICLE:789
#    
#    Action: "PROCESS_PAYMENT"
#    User: 456
#    Entity: PAYMENT:1234
#    New: {"amount": 100000, "status": "COMPLETED"}
# 
# 2. Why Audit Logs?
#    - Security: Detect unauthorized access
#    - Compliance: Legal requirements (GDPR, etc.)
#    - Debugging: Trace what happened
#    - Dispute resolution: Proof of actions
#    - Analytics: User behavior
# 
# 3. What to Log:
#    DO log:
#    - Authentication (login, logout)
#    - Authorization (access denials)
#    - Data modifications (create, update, delete)
#    - Admin actions
#    - Payment transactions
#    - Status changes
#    
#    DON'T log:
#    - Passwords (even hashed)
#    - Sensitive personal data
#    - Every read operation (too much data)
#    - System health checks
# 
# 4. IP Address Tracking:
#    Why: Security, fraud detection
#    Example uses:
#    - Detect account takeover (login from new location)
#    - Block suspicious IPs
#    - Geographic analytics
#    - Compliance (know where data accessed from)
#    
#    Privacy: Store IP hashed if required by law
# 
# 5. User Agent Tracking:
#    Browser/device information
#    Example: "Mozilla/5.0 (Windows NT 10.0; Win64; x64)..."
#    
#    Uses:
#    - Detect unusual devices
#    - Browser compatibility issues
#    - Mobile vs desktop analytics
#    - Fraud detection
# 
# 6. Old Value vs New Value:
#    Shows what changed:
#    Old: {"status": "PENDING_APPROVAL"}
#    New: {"status": "ACTIVE"}
#    
#    Benefits:
#    - Undo operations (if needed)
#    - Understand impact
#    - Track history
#    - Compliance reporting
# 
# 7. ON DELETE SET NULL for user_id:
#    If user deleted, don't delete audit logs
#    Set user_id to NULL instead
#    
#    Why: Audit logs must be permanent
#    Can't lose history when user deleted
#    NULL user_id = "deleted user"
# 
# 8. Performance Considerations:
#    Audit logs grow large quickly
#    Solutions:
#    - Archive old logs (> 1 year)
#    - Separate database for logs
#    - Compress JSON data
#    - Index only recent logs
#    - Regular cleanup policy
