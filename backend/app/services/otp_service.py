"""
OTP Service

Business logic for OTP generation and verification.
"""

import random
import string
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.models.user import User
from app.models.otp import OTPVerification


class OTPService:
    """Service for OTP operations."""
    
    OTP_LENGTH = 6
    OTP_EXPIRY_MINUTES = 10
    
    @staticmethod
    def generate_otp_code() -> str:
        """Generate a random 6-digit OTP code."""
        return ''.join(random.choices(string.digits, k=OTPService.OTP_LENGTH))
    
    @staticmethod
    def create_otp(
        user_id: int,
        otp_type: str,
        db: Session
    ) -> OTPVerification:
        """
        Generate and store OTP for user.
        
        Args:
            user_id: User ID
            otp_type: 'EMAIL' or 'PHONE'
            db: Database session
        
        Returns:
            OTPVerification: Created OTP record
        """
        # Invalidate any existing active OTPs for this user and type
        existing_otps = db.query(OTPVerification).filter(
            OTPVerification.user_id == user_id,
            OTPVerification.otp_type == otp_type,
            OTPVerification.is_verified == False,
            OTPVerification.is_expired == False
        ).all()
        
        for otp in existing_otps:
            otp.is_expired = True
        
        # Generate new OTP
        otp_code = OTPService.generate_otp_code()
        expires_at = datetime.utcnow() + timedelta(minutes=OTPService.OTP_EXPIRY_MINUTES)
        
        otp_record = OTPVerification(
            user_id=user_id,
            otp_code=otp_code,
            otp_type=otp_type,
            expires_at=expires_at
        )
        
        db.add(otp_record)
        db.commit()
        db.refresh(otp_record)
        
        return otp_record
    
    @staticmethod
    def verify_otp(
        user_id: int,
        otp_code: str,
        otp_type: str,
        db: Session
    ) -> bool:
        """
        Verify OTP code for user.
        
        Args:
            user_id: User ID
            otp_code: OTP code to verify
            otp_type: 'EMAIL' or 'PHONE'
            db: Database session
        
        Returns:
            bool: True if OTP is valid
        
        Raises:
            HTTPException: If OTP is invalid, expired, or already used
        """
        # Find OTP record
        otp_record = db.query(OTPVerification).filter(
            OTPVerification.user_id == user_id,
            OTPVerification.otp_code == otp_code,
            OTPVerification.otp_type == otp_type,
            OTPVerification.is_verified == False
        ).order_by(OTPVerification.created_at.desc()).first()
        
        if not otp_record:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid OTP code"
            )
        
        # Check if expired
        if datetime.utcnow() > otp_record.expires_at:
            otp_record.is_expired = True
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OTP has expired. Please request a new one."
            )
        
        # Mark as verified
        otp_record.is_verified = True
        otp_record.verified_at = datetime.utcnow()
        
        # Update user verification status
        user = db.query(User).filter(User.id == user_id).first()
        if user:
            user.is_verified = True
        
        db.commit()
        
        return True
    
    @staticmethod
    def send_otp_email(email: str, otp_code: str):
        """
        Send OTP via email.
        
        Mock implementation - in production, integrate with email service.
        """
        # TODO: Integrate with actual email service (SMTP/SendGrid/etc.)
        print(f"[MOCK] Sending OTP {otp_code} to {email}")
        # In production:
        # - Use aiosmtplib or SendGrid
        # - Use HTML template
        # - Handle failures gracefully
        pass
    
    @staticmethod
    def send_otp_sms(phone: str, otp_code: str):
        """
        Send OTP via SMS.
        
        Mock implementation - in production, integrate with SMS service.
        """
        # TODO: Integrate with SMS service (Twilio/MSG91/etc.)
        print(f"[MOCK] Sending OTP {otp_code} to {phone}")
        # In production:
        # - Use Twilio or MSG91
        # - Handle failures gracefully
        # - Track delivery status
        pass
