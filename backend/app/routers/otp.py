"""
OTP Verification Router

Endpoints for OTP generation and verification.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr

from app.core.dependencies import get_db, get_current_user
from app.models.user import User
from app.services.otp_service import OTPService
from app.utils.response import success_response


router = APIRouter(prefix="/otp", tags=["OTP Verification"])


class OTPGenerateRequest(BaseModel):
    """Request to generate OTP."""
    otp_type: str  # EMAIL or PHONE


class OTPVerifyRequest(BaseModel):
    """Request to verify OTP."""
    otp_code: str
    otp_type: str  # EMAIL or PHONE


@router.post(
    "/generate",
    summary="Generate OTP",
    description="Generate and send OTP for email or phone verification"
)
def generate_otp(
    request: OTPGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Generate OTP for current user.
    
    OTP will be sent via email or SMS depending on type.
    OTP expires in 10 minutes.
    """
    if request.otp_type not in ["EMAIL", "PHONE"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="otp_type must be 'EMAIL' or 'PHONE'"
        )
    
    # Create OTP
    otp_record = OTPService.create_otp(
        user_id=current_user.id,
        otp_type=request.otp_type,
        db=db
    )
    
    # Send OTP (mock in development)
    if request.otp_type == "EMAIL":
        OTPService.send_otp_email(current_user.email, otp_record.otp_code)
    else:
        # Get phone from profile
        if current_user.seller_profile:
            phone = current_user.seller_profile.phone
        elif current_user.buyer_profile:
            phone = current_user.buyer_profile.phone
        else:
            phone = None
        
        if not phone:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Phone number not found in profile"
            )
        
        OTPService.send_otp_sms(phone, otp_record.otp_code)
    
    return success_response(
        data={
            "otp_id": otp_record.id,
            "otp_type": otp_record.otp_type,
            "expires_at": otp_record.expires_at.isoformat(),
        },
        message=f"OTP sent successfully to your {request.otp_type.lower()}"
    )


@router.post(
    "/verify",
    summary="Verify OTP",
    description="Verify OTP code and mark user as verified"
)
def verify_otp(
    request: OTPVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Verify OTP code for current user.
    
    On successful verification, user.is_verified is set to True.
    """
    if request.otp_type not in ["EMAIL", "PHONE"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="otp_type must be 'EMAIL' or 'PHONE'"
        )
    
    # Verify OTP
    is_valid = OTPService.verify_otp(
        user_id=current_user.id,
        otp_code=request.otp_code,
        otp_type=request.otp_type,
        db=db
    )
    
    if is_valid:
        return success_response(
            data={
                "verified": True,
                "user_id": current_user.id,
                "email": current_user.email,
            },
            message="OTP verified successfully. Your account is now verified."
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP verification failed"
        )
