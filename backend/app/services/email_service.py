"""
Email Service

SMTP-based email notification service using aiosmtplib.
Sends transactional emails for payment confirmations, OTP codes, subscription updates, etc.
"""

import aiosmtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import List, Optional
from datetime import datetime
from decimal import Decimal

from app.core.config import settings


class EmailService:
    """
    Service for sending transactional emails via SMTP.
    
    Email Types:
    - OTP verification codes
    - Payment confirmations (seller advance, buyer subscription)
    - Vehicle listing status updates (approved, active, expired)
    - Subscription expiry notifications
    - Monthly billing notifications
    - Refund status updates
    
    Configuration:
    Set these environment variables:
    - SMTP_HOST: SMTP server (e.g., smtp.gmail.com)
    - SMTP_PORT: SMTP port (587 for TLS, 465 for SSL)
    - SMTP_USER: SMTP username/email
    - SMTP_PASSWORD: SMTP password or app-specific password
    - SMTP_FROM_EMAIL: Sender email address
    - SMTP_FROM_NAME: Sender name (default: "Car Marketplace")
    """
    
    def __init__(self):
        self.smtp_host = settings.SMTP_HOST
        self.smtp_port = settings.SMTP_PORT
        self.smtp_user = settings.SMTP_USER
        self.smtp_password = settings.SMTP_PASSWORD
        self.from_email = settings.SMTP_FROM_EMAIL
        self.from_name = settings.SMTP_FROM_NAME
        
        # Check if SMTP is configured
        self._is_configured = all([
            self.smtp_host,
            self.smtp_port,
            self.smtp_user,
            self.smtp_password,
            self.from_email
        ])
        
        if not self._is_configured:
            print("WARNING: SMTP not configured. Emails will be logged only (mock mode).")
    
    async def _send_email(
        self,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: Optional[str] = None
    ):
        """
        Send email via SMTP.
        
        Args:
            to_email: Recipient email address
            subject: Email subject
            html_body: HTML email body
            text_body: Plain text fallback (optional)
        
        If SMTP not configured, logs email instead (development mode).
        """
        # Mock mode: Log email instead of sending
        if not self._is_configured:
            print(f"\n📧 [MOCK EMAIL]")
            print(f"To: {to_email}")
            print(f"Subject: {subject}")
            print(f"Body: {text_body or html_body[:200]}...")
            print(f"[END MOCK EMAIL]\n")
            return
        
        # Create message
        message = MIMEMultipart("alternative")
        message["From"] = f"{self.from_name} <{self.from_email}>"
        message["To"] = to_email
        message["Subject"] = subject
        
        # Attach text and HTML parts
        if text_body:
            message.attach(MIMEText(text_body, "plain"))
        message.attach(MIMEText(html_body, "html"))
        
        # Send email (port 465 -> implicit SSL/TLS; 587/2525 -> STARTTLS)
        use_implicit_tls = int(self.smtp_port) == 465
        try:
            async with aiosmtplib.SMTP(
                hostname=self.smtp_host,
                port=int(self.smtp_port),
                use_tls=use_implicit_tls,
                start_tls=not use_implicit_tls,
            ) as smtp:
                await smtp.login(self.smtp_user, self.smtp_password)
                await smtp.send_message(message)
                print(f"✅ Email sent to {to_email}: {subject}")
        
        except Exception as e:
            print(f"❌ Failed to send email to {to_email}: {str(e)}")
            raise
    
    # ===== OTP EMAILS =====
    
    async def send_otp_email(self, to_email: str, otp_code: str, purpose: str):
        """
        Send OTP verification code via email.
        
        Args:
            to_email: Recipient email
            otp_code: 6-digit OTP code
            purpose: Purpose (e.g., "phone_verification", "password_reset")
        """
        subject = "Your OTP Verification Code"
        
        html_body = f"""
        <html>
            <body style="font-family: Arial, sans-serif; padding: 20px;">
                <h2>OTP Verification Code</h2>
                <p>Your OTP code for {purpose} is:</p>
                <h1 style="color: #4CAF50; font-size: 36px; letter-spacing: 5px;">{otp_code}</h1>
                <p>This code will expire in 10 minutes.</p>
                <p>If you didn't request this code, please ignore this email.</p>
                <hr style="border: 1px solid #ddd; margin: 20px 0;">
                <p style="color: #888; font-size: 12px;">
                    This is an automated email from Car Marketplace. Please do not reply.
                </p>
            </body>
        </html>
        """
        
        text_body = f"""
        OTP Verification Code
        
        Your OTP code for {purpose} is: {otp_code}
        
        This code will expire in 10 minutes.
        
        If you didn't request this code, please ignore this email.
        """
        
        await self._send_email(to_email, subject, html_body, text_body)

    async def send_password_reset_email(self, to_email: str, reset_token: str):
        """Send password reset link email."""
        subject = "Password Reset Request"
        reset_link = f"{settings.FRONTEND_URL}/reset-password?token={reset_token}"
        html_body = f"""
        <html>
            <body style="font-family: Arial, sans-serif; padding: 20px;">
                <h2>Password Reset Request</h2>
                <p>Click the link below to reset your password (valid for 1 hour):</p>
                <p><a href="{reset_link}">Reset Password</a></p>
                <p>If you did not request this reset, please ignore this email.</p>
            </body>
        </html>
        """
        text_body = f"Reset your password using this link (valid for 1 hour): {reset_link}"
        await self._send_email(to_email, subject, html_body, text_body)
    
    # ===== PAYMENT EMAILS =====
    
    async def send_seller_advance_confirmation(
        self,
        to_email: str,
        seller_name: str,
        vehicle_model: str,
        amount_paid: Decimal,
        payment_id: str,
        activated_at: datetime
    ):
        """
        Send confirmation email for seller advance payment.
        
        Triggered when: Seller pays advance and vehicle listing becomes ACTIVE.
        """
        subject = "Payment Successful - Your Vehicle Listing is Now Active!"
        
        html_body = f"""
        <html>
            <body style="font-family: Arial, sans-serif; padding: 20px;">
                <h2 style="color: #4CAF50;">✅ Payment Successful!</h2>
                <p>Hi {seller_name},</p>
                <p>Your advance payment has been received and your vehicle listing is now <strong>ACTIVE</strong>.</p>
                
                <div style="background: #f5f5f5; padding: 15px; border-radius: 5px; margin: 20px 0;">
                    <h3 style="margin-top: 0;">Payment Details</h3>
                    <p><strong>Vehicle:</strong> {vehicle_model}</p>
                    <p><strong>Amount Paid:</strong> ₹{amount_paid:,.2f}</p>
                    <p><strong>Payment ID:</strong> {payment_id}</p>
                    <p><strong>Activated At:</strong> {activated_at.strftime('%d %b %Y, %I:%M %p')}</p>
                </div>
                
                <p>Your vehicle is now visible to buyers on the platform. You can track views and leads in your seller dashboard.</p>
                
                <p style="margin-top: 30px;">
                    <a href="{settings.FRONTEND_URL}/seller/dashboard" 
                       style="background: #4CAF50; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px;">
                        View Dashboard
                    </a>
                </p>
                
                <hr style="border: 1px solid #ddd; margin: 20px 0;">
                <p style="color: #888; font-size: 12px;">
                    If you have any questions, contact us at support@carmarketplace.com
                </p>
            </body>
        </html>
        """
        
        text_body = f"""
        Payment Successful!
        
        Hi {seller_name},
        
        Your advance payment has been received and your vehicle listing is now ACTIVE.
        
        Payment Details:
        - Vehicle: {vehicle_model}
        - Amount Paid: ₹{amount_paid:,.2f}
        - Payment ID: {payment_id}
        - Activated At: {activated_at.strftime('%d %b %Y, %I:%M %p')}
        
        Your vehicle is now visible to buyers on the platform.
        
        View Dashboard: {settings.FRONTEND_URL}/seller/dashboard
        """
        
        await self._send_email(to_email, subject, html_body, text_body)
    
    async def send_buyer_subscription_confirmation(
        self,
        to_email: str,
        buyer_name: str,
        amount_paid: Decimal,
        payment_id: str,
        end_date: datetime,
        max_contacts: int
    ):
        """
        Send confirmation email for buyer subscription purchase.
        
        Triggered when: Buyer purchases subscription to unlock seller contacts.
        """
        subject = "Subscription Activated - Start Contacting Sellers!"
        
        days_remaining = (end_date - datetime.utcnow()).days
        
        html_body = f"""
        <html>
            <body style="font-family: Arial, sans-serif; padding: 20px;">
                <h2 style="color: #2196F3;">🎉 Subscription Activated!</h2>
                <p>Hi {buyer_name},</p>
                <p>Your subscription has been activated successfully. You can now unlock seller contacts!</p>
                
                <div style="background: #E3F2FD; padding: 15px; border-radius: 5px; margin: 20px 0;">
                    <h3 style="margin-top: 0;">Subscription Details</h3>
                    <p><strong>Amount Paid:</strong> ₹{amount_paid:,.2f}</p>
                    <p><strong>Payment ID:</strong> {payment_id}</p>
                    <p><strong>Valid Until:</strong> {end_date.strftime('%d %b %Y')}</p>
                    <p><strong>Days Remaining:</strong> {days_remaining} days</p>
                    <p><strong>Contacts Available:</strong> {max_contacts} unique sellers</p>
                </div>
                
                <p><strong>What you can do:</strong></p>
                <ul>
                    <li>Unlock contact details of up to {max_contacts} unique sellers</li>
                    <li>Contact the same seller multiple times (counts as 1)</li>
                    <li>Browse unlimited vehicle listings</li>
                </ul>
                
                <p style="margin-top: 30px;">
                    <a href="{settings.FRONTEND_URL}/buyer/vehicles" 
                       style="background: #2196F3; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px;">
                        Browse Vehicles
                    </a>
                </p>
                
                <hr style="border: 1px solid #ddd; margin: 20px 0;">
                <p style="color: #888; font-size: 12px;">
                    Your subscription will expire on {end_date.strftime('%d %b %Y')}
                </p>
            </body>
        </html>
        """
        
        text_body = f"""
        Subscription Activated!
        
        Hi {buyer_name},
        
        Your subscription has been activated successfully. You can now unlock seller contacts!
        
        Subscription Details:
        - Amount Paid: ₹{amount_paid:,.2f}
        - Payment ID: {payment_id}
        - Valid Until: {end_date.strftime('%d %b %Y')}
        - Days Remaining: {days_remaining} days
        - Contacts Available: {max_contacts} unique sellers
        
        What you can do:
        - Unlock contact details of up to {max_contacts} unique sellers
        - Contact the same seller multiple times (counts as 1)
        - Browse unlimited vehicle listings
        
        Browse Vehicles: {settings.FRONTEND_URL}/buyer/vehicles
        """
        
        await self._send_email(to_email, subject, html_body, text_body)
    
    # ===== VEHICLE STATUS EMAILS =====
    
    async def send_vehicle_approved_email(
        self,
        to_email: str,
        seller_name: str,
        vehicle_model: str,
        advance_amount: Decimal
    ):
        """
        Send notification when vehicle is approved by admin.
        
        Triggered when: Admin approves vehicle → status changes to PENDING_APPROVAL.
        Next step: Seller needs to pay advance.
        """
        subject = "Vehicle Approved - Pay Advance to Activate Listing"
        
        html_body = f"""
        <html>
            <body style="font-family: Arial, sans-serif; padding: 20px;">
                <h2 style="color: #4CAF50;">✅ Vehicle Approved!</h2>
                <p>Hi {seller_name},</p>
                <p>Great news! Your vehicle <strong>{vehicle_model}</strong> has been approved by our team.</p>
                
                <div style="background: #FFF3E0; padding: 15px; border-radius: 5px; margin: 20px 0;">
                    <h3 style="margin-top: 0;">Next Step: Pay Advance</h3>
                    <p>To activate your listing, please pay the advance amount:</p>
                    <h2 style="color: #FF9800; margin: 10px 0;">₹{advance_amount:,.2f}</h2>
                    <p>This covers approximately 10 months of listing charges.</p>
                </div>
                
                <p style="margin-top: 30px;">
                    <a href="{settings.FRONTEND_URL}/seller/vehicles" 
                       style="background: #FF9800; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px;">
                        Pay Advance Now
                    </a>
                </p>
                
                <hr style="border: 1px solid #ddd; margin: 20px 0;">
                <p style="color: #888; font-size: 12px;">
                    Your listing will be visible to buyers once payment is confirmed.
                </p>
            </body>
        </html>
        """
        
        text_body = f"""
        Vehicle Approved!
        
        Hi {seller_name},
        
        Great news! Your vehicle {vehicle_model} has been approved by our team.
        
        Next Step: Pay Advance
        
        To activate your listing, please pay the advance amount: ₹{advance_amount:,.2f}
        This covers approximately 10 months of listing charges.
        
        Pay Advance Now: {settings.FRONTEND_URL}/seller/vehicles
        """
        
        await self._send_email(to_email, subject, html_body, text_body)
    
    async def send_vehicle_expired_email(
        self,
        to_email: str,
        seller_name: str,
        vehicle_model: str,
        remaining_balance: Decimal
    ):
        """
        Send notification when vehicle listing expires due to insufficient balance.
        
        Triggered when: Monthly charge fails → balance = 0 → status = EXPIRED.
        """
        subject = "Vehicle Listing Expired - Insufficient Balance"
        
        html_body = f"""
        <html>
            <body style="font-family: Arial, sans-serif; padding: 20px;">
                <h2 style="color: #F44336;">⚠️ Listing Expired</h2>
                <p>Hi {seller_name},</p>
                <p>Your vehicle listing for <strong>{vehicle_model}</strong> has expired due to insufficient balance.</p>
                
                <div style="background: #FFEBEE; padding: 15px; border-radius: 5px; margin: 20px 0;">
                    <h3 style="margin-top: 0;">Balance Status</h3>
                    <p><strong>Remaining Balance:</strong> ₹{remaining_balance:,.2f}</p>
                    <p>Your listing is no longer visible to buyers.</p>
                </div>
                
                <p><strong>To reactivate your listing:</strong></p>
                <ol>
                    <li>Contact support to add balance</li>
                    <li>Or mark vehicle as SOLD if already sold</li>
                </ol>
                
                <p style="margin-top: 30px;">
                    <a href="{settings.FRONTEND_URL}/seller/support" 
                       style="background: #F44336; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px;">
                        Contact Support
                    </a>
                </p>
                
                <hr style="border: 1px solid #ddd; margin: 20px 0;">
                <p style="color: #888; font-size: 12px;">
                    If you've sold the vehicle, please mark it as SOLD in your dashboard.
                </p>
            </body>
        </html>
        """
        
        text_body = f"""
        Listing Expired
        
        Hi {seller_name},
        
        Your vehicle listing for {vehicle_model} has expired due to insufficient balance.
        
        Balance Status:
        - Remaining Balance: ₹{remaining_balance:,.2f}
        - Your listing is no longer visible to buyers.
        
        To reactivate your listing:
        1. Contact support to add balance
        2. Or mark vehicle as SOLD if already sold
        
        Contact Support: {settings.FRONTEND_URL}/seller/support
        """
        
        await self._send_email(to_email, subject, html_body, text_body)
    
    # ===== SUBSCRIPTION EXPIRY EMAILS =====
    
    async def send_subscription_expiry_reminder(
        self,
        to_email: str,
        buyer_name: str,
        days_remaining: int,
        end_date: datetime
    ):
        """
        Send reminder email before subscription expires.
        
        Triggered when: 2 days before expiry (can be scheduled).
        """
        subject = f"Subscription Expiring in {days_remaining} Days"
        
        html_body = f"""
        <html>
            <body style="font-family: Arial, sans-serif; padding: 20px;">
                <h2 style="color: #FF9800;">⏰ Subscription Expiring Soon</h2>
                <p>Hi {buyer_name},</p>
                <p>Your subscription will expire in <strong>{days_remaining} days</strong> on {end_date.strftime('%d %b %Y')}.</p>
                
                <div style="background: #FFF3E0; padding: 15px; border-radius: 5px; margin: 20px 0;">
                    <p>After expiry, you won't be able to unlock new seller contacts.</p>
                    <p>Renew now to continue browsing and contacting sellers!</p>
                </div>
                
                <p style="margin-top: 30px;">
                    <a href="{settings.FRONTEND_URL}/buyer/subscription" 
                       style="background: #FF9800; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px;">
                        Renew Subscription
                    </a>
                </p>
                
                <hr style="border: 1px solid #ddd; margin: 20px 0;">
                <p style="color: #888; font-size: 12px;">
                    Subscription cost: ₹1,000 for 7 days
                </p>
            </body>
        </html>
        """
        
        text_body = f"""
        Subscription Expiring Soon
        
        Hi {buyer_name},
        
        Your subscription will expire in {days_remaining} days on {end_date.strftime('%d %b %Y')}.
        
        After expiry, you won't be able to unlock new seller contacts.
        Renew now to continue browsing and contacting sellers!
        
        Renew Subscription: {settings.FRONTEND_URL}/buyer/subscription
        """
        
        await self._send_email(to_email, subject, html_body, text_body)
    
    # ===== MONTHLY BILLING EMAILS =====
    
    async def send_monthly_charge_notification(
        self,
        to_email: str,
        seller_name: str,
        vehicle_model: str,
        charge_amount: Decimal,
        remaining_balance: Decimal,
        charge_month: int,
        charge_year: int
    ):
        """
        Send notification after monthly charge is deducted.
        
        Triggered when: Monthly billing job runs (1st of each month).
        """
        subject = f"Monthly Charge Processed - {charge_month}/{charge_year}"
        
        html_body = f"""
        <html>
            <body style="font-family: Arial, sans-serif; padding: 20px;">
                <h2 style="color: #2196F3;">📋 Monthly Charge Processed</h2>
                <p>Hi {seller_name},</p>
                <p>Your monthly listing charge has been processed for <strong>{vehicle_model}</strong>.</p>
                
                <div style="background: #E3F2FD; padding: 15px; border-radius: 5px; margin: 20px 0;">
                    <h3 style="margin-top: 0;">Charge Details</h3>
                    <p><strong>Charge Month:</strong> {charge_month}/{charge_year}</p>
                    <p><strong>Amount Charged:</strong> ₹{charge_amount:,.2f}</p>
                    <p><strong>Remaining Balance:</strong> ₹{remaining_balance:,.2f}</p>
                </div>
                
                <p>Your listing remains active and visible to buyers.</p>
                
                <p style="margin-top: 30px;">
                    <a href="{settings.FRONTEND_URL}/seller/balance" 
                       style="background: #2196F3; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px;">
                        View Balance Details
                    </a>
                </p>
                
                <hr style="border: 1px solid #ddd; margin: 20px 0;">
                <p style="color: #888; font-size: 12px;">
                    If your balance runs low, please add funds to keep your listing active.
                </p>
            </body>
        </html>
        """
        
        text_body = f"""
        Monthly Charge Processed
        
        Hi {seller_name},
        
        Your monthly listing charge has been processed for {vehicle_model}.
        
        Charge Details:
        - Charge Month: {charge_month}/{charge_year}
        - Amount Charged: ₹{charge_amount:,.2f}
        - Remaining Balance: ₹{remaining_balance:,.2f}
        
        Your listing remains active and visible to buyers.
        
        View Balance Details: {settings.FRONTEND_URL}/seller/balance
        """
        
        await self._send_email(to_email, subject, html_body, text_body)


# Global email service instance
email_service = EmailService()
