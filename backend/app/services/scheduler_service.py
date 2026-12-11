"""
Scheduler Service

APScheduler-based task scheduling for automated jobs.
Handles monthly billing, subscription expiry, and cleanup tasks.
"""

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime
from sqlalchemy.orm import Session
from typing import Optional

from app.core.database import SessionLocal
from app.services.financial_service import FinancialService
from app.core.config import settings


class SchedulerService:
    """
    Centralized scheduler for automated background tasks.
    
    Jobs:
    - Monthly billing: Deduct 1% from active vehicle listings (1st of month at 00:00)
    - Subscription cleanup: Mark expired subscriptions as inactive (daily at 01:00)
    - OTP cleanup: Delete expired OTP codes (daily at 02:00)
    """
    
    def __init__(self, db_session_factory=None):
        """
        Initialize scheduler service.
        
        Args:
            db_session_factory: Optional database session factory for testing.
                              If None, uses production SessionLocal.
        """
        self.scheduler: Optional[AsyncIOScheduler] = None
        self._is_running = False
        self._db_session_factory = db_session_factory or SessionLocal
    
    def start(self):
        """
        Start the scheduler with all configured jobs.
        Called during application startup.
        """
        if self._is_running:
            print("⚠️ Scheduler already running")
            return
        
        # Initialize AsyncIOScheduler
        self.scheduler = AsyncIOScheduler(timezone="Asia/Kolkata")
        
        # Job 1: Monthly Billing (1st of every month at 00:00)
        self.scheduler.add_job(
            self._run_monthly_billing,
            trigger=CronTrigger(day=1, hour=0, minute=0, timezone="Asia/Kolkata"),
            id="monthly_billing",
            name="Process Monthly Charges for Active Vehicles",
            replace_existing=True,
            misfire_grace_time=3600  # Allow 1 hour grace period if server was down
        )
        
        # Job 2: Subscription Expiry Check (daily at 01:00)
        self.scheduler.add_job(
            self._cleanup_expired_subscriptions,
            trigger=CronTrigger(hour=1, minute=0, timezone="Asia/Kolkata"),
            id="subscription_cleanup",
            name="Mark Expired Subscriptions as Inactive",
            replace_existing=True
        )
        
        # Job 3: OTP Cleanup (daily at 02:00)
        self.scheduler.add_job(
            self._cleanup_expired_otps,
            trigger=CronTrigger(hour=2, minute=0, timezone="Asia/Kolkata"),
            id="otp_cleanup",
            name="Delete Expired OTP Codes",
            replace_existing=True
        )
        
        # Start scheduler
        self.scheduler.start()
        self._is_running = True
        
        print("SUCCESS: Scheduler started successfully")
        print("SCHEDULE: Scheduled jobs:")
        for job in self.scheduler.get_jobs():
            print(f"  - {job.name} (ID: {job.id})")
            print(f"    Next run: {job.next_run_time}")
    
    def stop(self):
        """
        Stop the scheduler gracefully.
        Called during application shutdown.
        """
        if self.scheduler and self._is_running:
            self.scheduler.shutdown(wait=True)
            self._is_running = False
            print("SUCCESS: Scheduler stopped successfully")
    
    async def _run_monthly_billing(self):
        """
        Job: Process monthly charges for all active vehicle listings.
        
        Runs: 1st of every month at 00:00 IST
        
        Process:
        1. Get current month/year
        2. Create database session
        3. Call FinancialService.process_monthly_charges_batch()
        4. Log results (successful, failed, total amount)
        5. Close session
        
        Error Handling:
        - If job fails, APScheduler will log the error
        - Next month's billing runs independently
        - Failed charges are logged in database
        """
        now = datetime.now()
        charge_month = now.month
        charge_year = now.year
        
        print(f"INFO: Starting monthly billing job for {charge_month}/{charge_year}")
        
        db: Session = self._db_session_factory()
        try:
            financial_service = FinancialService(db)
            
            # Process charges (dry_run=False for production)
            results = await financial_service.process_monthly_charges_batch(
                charge_month=charge_month,
                charge_year=charge_year,
                dry_run=False
            )
            
            # Calculate statistics
            total_vehicles = len(results)
            successful = sum(1 for r in results if r.success)
            failed = total_vehicles - successful
            total_amount = sum(r.charge_amount for r in results if r.success)
            
            print(f"SUCCESS: Monthly billing completed:")
            print(f"  - Total vehicles: {total_vehicles}")
            print(f"  - Successful charges: {successful}")
            print(f"  - Failed charges: {failed}")
            print(f"  - Total amount charged: ₹{total_amount}")
            
            # Log failed charges
            if failed > 0:
                print(f"⚠️ Failed charges:")
                for result in results:
                    if not result.success:
                        print(f"  - Vehicle {result.vehicle_id}: {result.message}")
        
        except Exception as e:
            print(f"ERROR: Monthly billing job failed: {str(e)}")
            db.rollback()
            raise
        
        finally:
            db.close()
    
    async def _cleanup_expired_subscriptions(self):
        """
        Job: Mark expired buyer subscriptions as inactive.
        
        Runs: Daily at 01:00 IST
        
        Process:
        1. Find all subscriptions where end_date < now AND is_active = True
        2. Set is_active = False
        3. Log count of deactivated subscriptions
        
        Purpose:
        - Prevents expired subscriptions from accessing seller contacts
        - Keeps subscription state consistent
        """
        from app.models.subscription import BuyerSubscription
        from sqlalchemy import and_
        
        print("INFO: Starting subscription cleanup job")
        
        db: Session = self._db_session_factory()
        try:
            now = datetime.utcnow()
            
            # Find expired subscriptions
            expired_subscriptions = db.query(BuyerSubscription).filter(
                and_(
                    BuyerSubscription.is_active == True,
                    BuyerSubscription.end_date < now
                )
            ).all()
            
            # Deactivate them
            count = 0
            for subscription in expired_subscriptions:
                subscription.is_active = False
                count += 1
            
            if count > 0:
                db.commit()
                print(f"SUCCESS: Deactivated {count} expired subscriptions")
            else:
                print("SUCCESS: No expired subscriptions found")
        
        except Exception as e:
            print(f"ERROR: Subscription cleanup job failed: {str(e)}")
            db.rollback()
            raise
        
        finally:
            db.close()
    
    async def _cleanup_expired_otps(self):
        """
        Job: Delete expired OTP codes from database.
        
        Runs: Daily at 02:00 IST
        
        Process:
        1. Find all OTPs where expires_at < now
        2. Delete them
        3. Log count of deleted OTPs
        
        Purpose:
        - Keeps OTP table size manageable
        - Removes stale data
        - Security: expired OTPs can't be verified
        """
        from app.models.otp import OTPVerification
        
        print("INFO: Starting OTP cleanup job")
        
        db: Session = self._db_session_factory()
        try:
            now = datetime.utcnow()
            
            # Find expired OTPs
            expired_otps = db.query(OTPVerification).filter(OTPVerification.expires_at < now).all()
            
            # Delete them
            count = 0
            for otp in expired_otps:
                db.delete(otp)
                count += 1
            
            if count > 0:
                db.commit()
                print(f"SUCCESS: Deleted {count} expired OTP codes")
            else:
                print("SUCCESS: No expired OTPs found")
        
        except Exception as e:
            print(f"ERROR: OTP cleanup job failed: {str(e)}")
            db.rollback()
            raise
        
        finally:
            db.close()
    
    def get_job_status(self) -> dict:
        """
        Get status of all scheduled jobs.
        
        Returns:
            dict with job details (id, name, next_run_time)
        
        Used by admin API to check scheduler health.
        """
        if not self._is_running or not self.scheduler:
            return {
                "scheduler_running": False,
                "jobs": []
            }
        
        jobs = []
        for job in self.scheduler.get_jobs():
            jobs.append({
                "id": job.id,
                "name": job.name,
                "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None,
                "trigger": str(job.trigger)
            })
        
        return {
            "scheduler_running": True,
            "timezone": "Asia/Kolkata",
            "jobs": jobs
        }
    
    async def trigger_job_manually(self, job_id: str):
        """
        Manually trigger a scheduled job (admin use).
        
        Args:
            job_id: Job identifier (monthly_billing, subscription_cleanup, otp_cleanup)
        
        Raises:
            ValueError: If job_id not found
        
        Used for:
        - Testing scheduler jobs
        - Running billing manually if needed
        - Forcing cleanup outside schedule
        """
        if not self._is_running or not self.scheduler:
            raise ValueError("Scheduler not running")
        
        job = self.scheduler.get_job(job_id)
        if not job:
            raise ValueError(f"Job '{job_id}' not found")
        
        print(f"INFO: Manually triggering job: {job_id}")
        
        # Run job immediately
        if job_id == "monthly_billing":
            await self._run_monthly_billing()
        elif job_id == "subscription_cleanup":
            await self._cleanup_expired_subscriptions()
        elif job_id == "otp_cleanup":
            await self._cleanup_expired_otps()
        else:
            raise ValueError(f"Unknown job_id: {job_id}")


# Global scheduler instance
scheduler_service = SchedulerService()
