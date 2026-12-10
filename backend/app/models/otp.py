"""
OTP Verification Model

Stores one-time passwords for email/phone verification.
"""

from datetime import datetime, timedelta
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship

from app.core.database import Base


class OTPVerification(Base):
    """
    OTP verification records.
    
    Stores OTP codes for user verification with expiry.
    OTPs expire after 10 minutes and can only be used once.
    """
    
    __tablename__ = "otp_verifications"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # OTP Details
    otp_code = Column(String(6), nullable=False)  # 6-digit code
    otp_type = Column(String(20), nullable=False)  # EMAIL or PHONE
    
    # Status
    is_verified = Column(Boolean, default=False, nullable=False)
    is_expired = Column(Boolean, default=False, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    verified_at = Column(DateTime, nullable=True)
    
    # Relationships
    user = relationship("User", back_populates="otp_verifications")
    
    def __repr__(self):
        return f"<OTPVerification(id={self.id}, user_id={self.user_id}, type='{self.otp_type}', verified={self.is_verified})>"
    
    @property
    def is_valid(self) -> bool:
        """Check if OTP is still valid (not expired and not used)."""
        return not self.is_verified and not self.is_expired and datetime.utcnow() < self.expires_at
