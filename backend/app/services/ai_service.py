"""
AI Service
Supports mock implementations (USE_MOCK_AI=True) and live Groq inference (USE_MOCK_AI=False).
"""

import json
import random
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, func

from app.core.config import settings
from app.models.vehicle import Vehicle, ListingStatus
from app.models.seller import SellerProfile
from app.models.user import UserRole
from app.models.document import VehicleDocument, VehicleImage, DocumentVerification, DocumentVerificationStatus
from app.models.ai_integration import VehicleConditionReport, PriceRecommendation
from app.models.subscription import VehicleComparison
from app.schemas.ai import (
    DocumentVerificationResponse,
    ExtractedDocumentData,
    DocumentVerificationIssue,
    DocumentVerificationStatus as VerificationStatus,
    ConditionAssessmentResponse,
    DamageDetail,
    VehicleConditionRating,
    PriceRecommendationResponse,
    PriceFactorDetail,
    VehicleComparisonRequest,
    VehicleComparisonResponse,
    VehicleComparisonItem,
    VerificationStatusResponse,
)
from app.services.groq_client import GroqAIClient
from app.services.storage_service import StorageService
from fastapi import HTTPException, status


class AIService:
    """AI Service supporting offline mock mode and live Groq vision/text inference."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _get_groq() -> GroqAIClient:
        """Instantiate Groq client dynamically from current settings."""
        return GroqAIClient()

    @staticmethod
    def _clamp_float(val: Any, min_val: float, max_val: float, default: float) -> float:
        """Convert value safely to float within [min_val, max_val]."""
        try:
            num = float(val)
        except (TypeError, ValueError):
            return default
        return max(min_val, min(max_val, num))

    @staticmethod
    def _coerce_int(val: Any, default: int, min_val: Optional[int] = None) -> int:
        """Convert value safely to int with optional lower bound."""
        try:
            num = int(round(float(val)))
        except (TypeError, ValueError):
            num = default
        if min_val is not None:
            return max(min_val, num)
        return num

    @staticmethod
    def _opt_str(val: Any) -> Optional[str]:
        """Coerce optional scalar value to stripped non-empty string or None."""
        if val is None:
            return None
        s = str(val).strip()
        return s if s else None

    def _verify_vehicle_access(self, vehicle: Vehicle, user_id: Optional[int], user_role: Optional[str]) -> None:
        """Enforce seller ownership or admin role when accessing private AI endpoints."""
        if user_id is None:
            return
        if user_role in (UserRole.ADMIN, UserRole.ADMIN.value):
            return
        seller = self.db.query(SellerProfile).filter(
            SellerProfile.user_id == user_id,
            SellerProfile.id == vehicle.seller_id,
        ).first()
        if not seller:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access AI actions for this vehicle",
            )

    def verify_document(
        self,
        document_id: int,
        vehicle_id: int,
        user_id: Optional[int] = None,
        user_role: Optional[str] = None,
    ) -> DocumentVerificationResponse:
        """
        Mock document verification using AI (OCR extraction, classification, consistency & readability check).
        """
        document = self.db.query(VehicleDocument).filter(
            VehicleDocument.id == document_id
        ).first()
        if not document:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document with ID {document_id} not found"
            )

        vehicle = self.db.query(Vehicle).filter(
            Vehicle.id == vehicle_id
        ).first()
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found"
            )

        if document.vehicle_id != vehicle_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Document does not belong to the specified vehicle",
            )

        self._verify_vehicle_access(vehicle, user_id, user_role)

        if not settings.USE_MOCK_AI:
            return self._verify_document_groq(document=document, vehicle=vehicle)

        seller_name = vehicle.seller.full_name if vehicle.seller else f"Owner {vehicle_id}"
        extracted_data = ExtractedDocumentData(
            registration_number=vehicle.registration_number,
            owner_name=seller_name,
            vehicle_make=vehicle.brand,
            vehicle_model=vehicle.model,
            registration_date=f"{vehicle.registration_year}-01-15",
            engine_number=f"ENG{random.randint(100000, 999999)}",
            chassis_number=f"CHS{random.randint(100000, 999999)}",
            fuel_type=vehicle.fuel_type
        )

        # Deterministic checks for readability / suspicious filename / missing size, plus mock variance
        issues: List[DocumentVerificationIssue] = []
        fname_lower = (document.file_name or "").lower()
        if any(flag in fname_lower for flag in ["fake", "tamper", "invalid", "blur", "unreadable"]):
            verification_status = VerificationStatus.SUSPICIOUS
            issues.append(DocumentVerificationIssue(
                issue_type="suspicious",
                description="Document filename or readability pattern flagged for manual review",
                severity="high"
            ))
            confidence_score = 0.55
        elif document.file_size is not None and document.file_size < 100:
            verification_status = VerificationStatus.NEEDS_REVIEW
            issues.append(DocumentVerificationIssue(
                issue_type="readability",
                description="Document file size too small; image/PDF quality requires review",
                severity="medium"
            ))
            confidence_score = 0.65
        else:
            is_verified = random.random() < 0.9
            verification_status = (
                VerificationStatus.VERIFIED if is_verified
                else VerificationStatus.NEEDS_REVIEW
            )
            if not is_verified:
                issues.append(DocumentVerificationIssue(
                    issue_type="needs_review",
                    description="Mock issue: Document quality needs manual review",
                    severity="medium"
                ))
            confidence_score = round(
                random.uniform(0.85, 0.98) if is_verified else random.uniform(0.60, 0.75),
                2,
            )

        self._store_verification_result(
            document=document,
            vehicle_id=vehicle_id,
            verification_status=verification_status,
            confidence_score=confidence_score,
            extracted_data=extracted_data,
            issues=issues
        )

        return DocumentVerificationResponse(
            is_mock=True,
            document_id=document_id,
            vehicle_id=vehicle_id,
            verification_status=verification_status,
            confidence_score=confidence_score,
            extracted_data=extracted_data,
            issues_found=issues,
            processing_time_ms=random.randint(1000, 2500)
        )

    def _verify_document_groq(
        self,
        document: VehicleDocument,
        vehicle: Vehicle,
    ) -> DocumentVerificationResponse:
        """Verify an uploaded image or PDF document using Groq Vision / Text JSON mode."""
        groq = self._get_groq()
        groq.ensure_configured()

        raw_bytes = StorageService().download_file_sync(document.file_name)
        is_pdf = raw_bytes.lstrip().startswith(b"%PDF") or (document.file_name or "").lower().endswith(".pdf")

        pdf_text = ""
        image_urls: List[str] = []
        if is_pdf:
            pdf_text, image_urls = GroqAIClient.extract_pdf_content(raw_bytes)
            if not pdf_text and not image_urls:
                extracted_data = ExtractedDocumentData()
                issues = [
                    DocumentVerificationIssue(
                        issue_type="readability",
                        description="PDF contains no extractable text or embedded raster images; manual review required.",
                        severity="medium",
                    )
                ]
                self._store_verification_result(
                    document=document,
                    vehicle_id=vehicle.id,
                    verification_status=VerificationStatus.NEEDS_REVIEW,
                    confidence_score=0.25,
                    extracted_data=extracted_data,
                    issues=issues,
                    verified_by_label="AI_GROQ",
                )
                return DocumentVerificationResponse(
                    is_mock=False,
                    document_id=document.id,
                    vehicle_id=vehicle.id,
                    verification_status=VerificationStatus.NEEDS_REVIEW,
                    confidence_score=0.25,
                    extracted_data=extracted_data,
                    issues_found=issues,
                    processing_time_ms=10,
                )
        else:
            img_url = GroqAIClient.bytes_to_data_url(raw_bytes, document.file_name)
            if not img_url:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Unsupported document file encoding for live AI verification",
                )
            image_urls = [img_url]

        seller_name = vehicle.seller.full_name if vehicle.seller else None
        prompt = (
            "You are verifying an Indian vehicle listing document for a car marketplace. "
            "Extract visible fields, classify/check consistency against the seller listing, assess readability and tampering risk, "
            "and respond ONLY as valid JSON matching this schema:\n"
            "{\n"
            '  "verification_status": "VERIFIED" | "REJECTED" | "SUSPICIOUS" | "NEEDS_REVIEW",\n'
            '  "confidence_score": float (0.0 to 1.0),\n'
            '  "extracted_data": {\n'
            '    "registration_number": string or null,\n'
            '    "owner_name": string or null,\n'
            '    "vehicle_make": string or null,\n'
            '    "vehicle_model": string or null,\n'
            '    "registration_date": string or null,\n'
            '    "engine_number": string or null,\n'
            '    "chassis_number": string or null,\n'
            '    "fuel_type": string or null\n'
            "  },\n"
            '  "issues_found": [{"issue_type": "mismatch"|"readability"|"suspicious"|"missing_field", "description": string, "severity": "low"|"medium"|"high"}]\n'
            "}\n"
            f"Declared Listing Info: document_type={document.document_type}, brand={vehicle.brand}, model={vehicle.model}, "
            f"registration_year={vehicle.registration_year}, registration_number={vehicle.registration_number}, "
            f"fuel_type={vehicle.fuel_type}, seller_name={seller_name}."
        )
        if pdf_text:
            prompt += f"\n\nExtracted Document Text:\n{pdf_text[:4000]}"

        if image_urls:
            result, elapsed_ms = groq.vision_json(prompt_text=prompt, image_data_urls=image_urls)
        else:
            result, elapsed_ms = groq.chat_json(messages=[{"role": "user", "content": prompt}])

        status_raw = str(result.get("verification_status", "NEEDS_REVIEW")).strip().upper()
        try:
            verification_status = VerificationStatus(status_raw)
        except ValueError:
            verification_status = VerificationStatus.NEEDS_REVIEW

        confidence_score = round(self._clamp_float(result.get("confidence_score"), 0.0, 1.0, 0.7), 2)
        ext_raw = result.get("extracted_data") if isinstance(result.get("extracted_data"), dict) else {}
        extracted_data = ExtractedDocumentData(
            registration_number=self._opt_str(ext_raw.get("registration_number")),
            owner_name=self._opt_str(ext_raw.get("owner_name")),
            vehicle_make=self._opt_str(ext_raw.get("vehicle_make")),
            vehicle_model=self._opt_str(ext_raw.get("vehicle_model")),
            registration_date=self._opt_str(ext_raw.get("registration_date")),
            engine_number=self._opt_str(ext_raw.get("engine_number")),
            chassis_number=self._opt_str(ext_raw.get("chassis_number")),
            fuel_type=self._opt_str(ext_raw.get("fuel_type")),
        )

        issues: List[DocumentVerificationIssue] = []
        for item in result.get("issues_found") or []:
            if isinstance(item, dict) and item.get("description"):
                sev = str(item.get("severity", "medium")).lower()
                if sev not in {"low", "medium", "high"}:
                    sev = "medium"
                issues.append(
                    DocumentVerificationIssue(
                        issue_type=str(item.get("issue_type", "review")),
                        description=str(item["description"]),
                        severity=sev,
                    )
                )

        self._store_verification_result(
            document=document,
            vehicle_id=vehicle.id,
            verification_status=verification_status,
            confidence_score=confidence_score,
            extracted_data=extracted_data,
            issues=issues,
            verified_by_label="AI_GROQ",
        )

        return DocumentVerificationResponse(
            is_mock=False,
            document_id=document.id,
            vehicle_id=vehicle.id,
            verification_status=verification_status,
            confidence_score=confidence_score,
            extracted_data=extracted_data,
            issues_found=issues,
            processing_time_ms=elapsed_ms,
        )

    def _store_verification_result(
        self,
        document: VehicleDocument,
        vehicle_id: int,
        verification_status: VerificationStatus,
        confidence_score: float,
        extracted_data: ExtractedDocumentData,
        issues: List[DocumentVerificationIssue],
        verified_by_label: str = "AI_MOCK",
    ):
        """Store verification result in database (JSON serialized for SQLite & Postgres)."""
        status_mapping = {
            VerificationStatus.VERIFIED: DocumentVerificationStatus.VERIFIED,
            VerificationStatus.REJECTED: DocumentVerificationStatus.REJECTED,
            VerificationStatus.SUSPICIOUS: DocumentVerificationStatus.SUSPICIOUS,
            VerificationStatus.NEEDS_REVIEW: DocumentVerificationStatus.PENDING,
        }

        mapped_status = status_mapping[verification_status].value
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        verification = DocumentVerification(
            vehicle_document_id=document.id,
            vehicle_id=vehicle_id,
            verification_type=f"AI_OCR_{document.document_type}",
            extracted_data=json.dumps(extracted_data.model_dump()),
            verification_status=mapped_status,
            confidence_score=confidence_score,
            issues_found=json.dumps([issue.model_dump() for issue in issues]),
            processed_at=now
        )
        document.verification_status = mapped_status
        if mapped_status == DocumentVerificationStatus.VERIFIED.value:
            document.verified_at = now
            document.verified_by = verified_by_label

        self.db.add(verification)
        self.db.commit()
    
    def get_verification_status(
        self,
        document_id: int
    ) -> VerificationStatusResponse:
        """
        Get verification status for a document.
        
        Args:
            document_id: ID of document
            
        Returns:
            VerificationStatusResponse
            
        Raises:
            HTTPException: If document not found
        """
        # Get document
        document = self.db.query(VehicleDocument).filter(
            VehicleDocument.id == document_id
        ).first()
        
        if not document:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document with ID {document_id} not found"
            )
        
        # Get latest verification
        verification = self.db.query(DocumentVerification).filter(
            DocumentVerification.vehicle_document_id == document_id
        ).order_by(DocumentVerification.processed_at.desc()).first()
        
        if not verification:
            return VerificationStatusResponse(
                document_id=document_id,
                vehicle_id=document.vehicle_id,
                has_verification=False
            )
        
        # Map model status back to schema status
        status_mapping = {
            DocumentVerificationStatus.VERIFIED: VerificationStatus.VERIFIED,
            DocumentVerificationStatus.REJECTED: VerificationStatus.REJECTED,
            DocumentVerificationStatus.SUSPICIOUS: VerificationStatus.SUSPICIOUS,
            DocumentVerificationStatus.PENDING: VerificationStatus.NEEDS_REVIEW,
        }
        
        return VerificationStatusResponse(
            document_id=document_id,
            vehicle_id=document.vehicle_id,
            verification_status=status_mapping.get(verification.verification_status),
            confidence_score=verification.confidence_score,
            has_verification=True,
            processed_at=verification.processed_at
        )
    
    # ========================================================================
    # CONDITION ASSESSMENT
    # ========================================================================
    
    def assess_vehicle_condition(
        self,
        vehicle_id: int,
        user_id: Optional[int] = None,
        user_role: Optional[str] = None,
    ) -> ConditionAssessmentResponse:
        """Mock vehicle condition assessment using AI image analysis."""
        vehicle = self.db.query(Vehicle).filter(
            Vehicle.id == vehicle_id
        ).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found"
            )

        self._verify_vehicle_access(vehicle, user_id, user_role)

        if not settings.USE_MOCK_AI:
            return self._assess_vehicle_condition_groq(vehicle)

        condition_score = round(random.uniform(60.0, 95.0), 1)
        
        # Determine overall condition based on score
        if condition_score >= 85:
            overall_condition = VehicleConditionRating.EXCELLENT
        elif condition_score >= 70:
            overall_condition = VehicleConditionRating.GOOD
        elif condition_score >= 55:
            overall_condition = VehicleConditionRating.FAIR
        else:
            overall_condition = VehicleConditionRating.POOR
        
        # Generate mock damage (40% chance of minor damage)
        damage_detected = random.random() < 0.4
        damage_details = []
        total_repair_estimate = 0
        
        if damage_detected:
            # Generate 1-3 damage items
            num_damages = random.randint(1, 3)
            damage_locations = ["front bumper", "rear bumper", "driver door", "passenger door", "hood", "trunk"]
            damage_types = ["scratch", "dent", "paint chip", "rust spot"]
            severities = ["minor", "moderate"]
            
            for _ in range(num_damages):
                repair_cost = random.randint(1000, 5000)
                total_repair_estimate += repair_cost
                
                damage_details.append(DamageDetail(
                    location=random.choice(damage_locations),
                    damage_type=random.choice(damage_types),
                    severity=random.choice(severities),
                    estimated_repair_cost=repair_cost
                ))
        
        # Generate recommendations
        recommendations = []
        if overall_condition == VehicleConditionRating.EXCELLENT:
            recommendations.append("Vehicle is in excellent condition")
            recommendations.append("Well-maintained, ready for immediate sale")
        elif overall_condition == VehicleConditionRating.GOOD:
            recommendations.append("Vehicle is in good overall condition")
            if damage_detected:
                recommendations.append("Minor cosmetic repairs recommended before sale")
        elif overall_condition == VehicleConditionRating.FAIR:
            recommendations.append("Vehicle shows normal wear and tear")
            recommendations.append("Consider repairs to improve market value")
        else:
            recommendations.append("Vehicle requires significant attention")
            recommendations.append("Major repairs needed before listing")
        
        # Store condition report in database
        self._store_condition_report(
            vehicle_id=vehicle_id,
            overall_condition=overall_condition,
            condition_score=condition_score,
            damage_detected=damage_detected,
            damage_details=damage_details,
            recommendations=recommendations
        )
        
        # Return mock response
        return ConditionAssessmentResponse(
            is_mock=True,
            vehicle_id=vehicle_id,
            overall_condition=overall_condition,
            condition_score=round(condition_score, 1),
            damage_detected=damage_detected,
            damage_details=damage_details,
            recommendations=recommendations,
            total_repair_estimate=total_repair_estimate if damage_detected else None,
            processing_time_ms=random.randint(2000, 4000)
        )

    def _assess_vehicle_condition_groq(self, vehicle: Vehicle) -> ConditionAssessmentResponse:
        """Inspect uploaded vehicle photos and listing condition specs via Groq Vision."""
        groq = self._get_groq()
        groq.ensure_configured()

        images = (
            self.db.query(VehicleImage)
            .filter(VehicleImage.vehicle_id == vehicle.id)
            .order_by(VehicleImage.image_order)
            .limit(5)
            .all()
        )
        image_urls: List[str] = []
        storage = StorageService()
        for img in images:
            try:
                raw_bytes = storage.download_file_sync(img.file_name)
                url = GroqAIClient.bytes_to_data_url(raw_bytes, img.file_name)
                if url:
                    image_urls.append(url)
            except HTTPException:
                continue

        prompt = (
            "Assess this used vehicle condition for an Indian car marketplace and reply ONLY with valid JSON:\n"
            "{\n"
            '  "photo_findings": [{"photo_index": int, "description": string, "visible_damage": string | null}],\n'
            '  "overall_condition": "EXCELLENT" | "GOOD" | "FAIR" | "POOR",\n'
            '  "condition_score": float (0.0 to 100.0),\n'
            '  "damage_detected": boolean,\n'
            '  "damage_details": [{"location": string, "damage_type": string, "severity": "minor"|"moderate"|"major", "estimated_repair_cost": int}],\n'
            '  "recommendations": [string]\n'
            "}\n"
            f"Vehicle Specs: {vehicle.manufacturing_year} {vehicle.brand} {vehicle.model} ({vehicle.variant or 'Standard'}), "
            f"km={vehicle.kilometers_driven}, owners={vehicle.num_owners}, "
            f"declared engine={vehicle.engine_condition}, exterior={vehicle.exterior_condition}, interior={vehicle.interior_condition}, "
            f"accident_history={vehicle.accident_history or 'None reported'}, photos_supplied={len(image_urls)}."
        )
        if image_urls:
            prompt += (
                " Describe each photo strictly from what is visible, independently of the listing text; if a photo "
                "shows a different vehicle than the listing (make/model/colour/era), say so in visible_damage as "
                "'photo does not match listing'. First fill photo_findings with one entry per attached photo (1-based, in order), noting any "
                "visible damage (dents, scratches, cracked or broken lights/glass, rust, paint damage, misaligned "
                "panels). Every damage noted in photo_findings MUST also appear in damage_details and set "
                "damage_detected=true. Visual evidence overrides the seller-declared condition and accident history."
            )
        if not image_urls:
            prompt += " Note: Zero photos were supplied; do not invent visible body damage and include a recommendation to upload vehicle photos."
            result, elapsed_ms = groq.chat_json(messages=[{"role": "user", "content": prompt}])
        else:
            result, elapsed_ms = groq.vision_json(prompt_text=prompt, image_data_urls=image_urls)

        condition_score = round(self._clamp_float(result.get("condition_score"), 0.0, 100.0, 75.0), 1)
        cond_raw = str(result.get("overall_condition", "")).strip().upper()
        try:
            overall_condition = VehicleConditionRating(cond_raw)
        except ValueError:
            if condition_score >= 85:
                overall_condition = VehicleConditionRating.EXCELLENT
            elif condition_score >= 70:
                overall_condition = VehicleConditionRating.GOOD
            elif condition_score >= 55:
                overall_condition = VehicleConditionRating.FAIR
            else:
                overall_condition = VehicleConditionRating.POOR

        damage_details: List[DamageDetail] = []
        for item in result.get("damage_details") or []:
            if isinstance(item, dict) and item.get("location"):
                sev = str(item.get("severity", "minor")).lower()
                if sev not in {"minor", "moderate", "major"}:
                    sev = "minor"
                cost = self._coerce_int(item.get("estimated_repair_cost"), 0, min_val=0)
                damage_details.append(
                    DamageDetail(
                        location=str(item["location"]),
                        damage_type=str(item.get("damage_type", "cosmetic")),
                        severity=sev,
                        estimated_repair_cost=cost if cost > 0 else None,
                    )
                )

        # Safety net: promote damage the model noted per photo but left out of damage_details.
        if not damage_details:
            for finding in result.get("photo_findings") or []:
                if isinstance(finding, dict) and finding.get("visible_damage"):
                    damage_details.append(
                        DamageDetail(
                            location=f"photo {finding.get('photo_index', '?')}",
                            damage_type=str(finding.get("visible_damage"))[:200],
                            severity="moderate",
                            estimated_repair_cost=None,
                        )
                    )
        damage_detected = bool(result.get("damage_detected")) or bool(damage_details)
        total_repair = sum(d.estimated_repair_cost or 0 for d in damage_details) if damage_detected else 0
        recommendations = [str(r) for r in (result.get("recommendations") or []) if str(r).strip()]
        if not image_urls:
            recommendations.append("Upload vehicle photos to enable full visual damage inspection.")
        if not recommendations:
            recommendations.append(f"Condition rated {overall_condition.value} with score {condition_score}.")

        self._store_condition_report(
            vehicle_id=vehicle.id,
            overall_condition=overall_condition,
            condition_score=condition_score,
            damage_detected=damage_detected,
            damage_details=damage_details,
            recommendations=recommendations,
        )

        return ConditionAssessmentResponse(
            is_mock=False,
            vehicle_id=vehicle.id,
            overall_condition=overall_condition,
            condition_score=condition_score,
            damage_detected=damage_detected,
            damage_details=damage_details,
            recommendations=recommendations,
            total_repair_estimate=total_repair if (damage_detected and total_repair > 0) else None,
            processing_time_ms=elapsed_ms,
        )
    
    def _store_condition_report(
        self,
        vehicle_id: int,
        overall_condition: VehicleConditionRating,
        condition_score: float,
        damage_detected: bool,
        damage_details: List[DamageDetail],
        recommendations: List[str]
    ):
        """Store condition report in database"""
        report = VehicleConditionReport(
            vehicle_id=vehicle_id,
            damage_detected=damage_detected,
            condition_score=condition_score,
            damage_details=json.dumps([d.model_dump() for d in damage_details]),
            recommendations=json.dumps(recommendations),
            processed_at=datetime.now(timezone.utc).replace(tzinfo=None)
        )
        
        self.db.add(report)
        self.db.commit()
    
    # ========================================================================
    # PRICE RECOMMENDATION
    # ========================================================================
    
    def recommend_price(
        self,
        vehicle_id: int,
        user_id: Optional[int] = None,
        user_role: Optional[str] = None,
    ) -> PriceRecommendationResponse:
        """Mock price recommendation using AI market analysis."""
        vehicle = self.db.query(Vehicle).filter(
            Vehicle.id == vehicle_id
        ).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found"
            )

        self._verify_vehicle_access(vehicle, user_id, user_role)

        if not settings.USE_MOCK_AI:
            return self._recommend_price_groq(vehicle)

        # Base price (use current selling price as reference)
        base_price = vehicle.selling_price
        
        # Apply mock adjustments
        # Vehicle age factor (-5% per year)
        current_year = datetime.now().year
        vehicle_age = current_year - vehicle.manufacturing_year
        age_adjustment = 1 - (vehicle_age * 0.05)
        
        # Mileage factor (reduce if > 50k km)
        mileage_adjustment = 1.0
        if vehicle.kilometers_driven > 50000:
            mileage_adjustment = 0.95
        if vehicle.kilometers_driven > 100000:
            mileage_adjustment = 0.85
        
        # Condition factor (random since we may not have assessment)
        condition_adjustment = random.uniform(0.95, 1.05)
        
        # Calculate recommended price
        recommended_price = int(
            float(base_price) * age_adjustment * mileage_adjustment * condition_adjustment
        )
        
        # Price range (±10%)
        price_range_min = int(recommended_price * 0.9)
        price_range_max = int(recommended_price * 1.1)
        
        # Generate mock factors
        factors = [
            PriceFactorDetail(
                factor="vehicle_age",
                impact="decreases" if age_adjustment < 1 else "neutral",
                weight=0.30,
                description=f"Vehicle is {vehicle_age} years old"
            ),
            PriceFactorDetail(
                factor="kilometers_driven",
                impact="decreases" if mileage_adjustment < 1 else "neutral",
                weight=0.25,
                description=f"Vehicle has {vehicle.kilometers_driven:,} km on odometer"
            ),
            PriceFactorDetail(
                factor="brand_demand",
                impact="increases",
                weight=0.20,
                description=f"{vehicle.brand} has good market demand"
            ),
            PriceFactorDetail(
                factor="fuel_type",
                impact="neutral",
                weight=0.15,
                description=f"{vehicle.fuel_type} vehicles have stable demand"
            ),
            PriceFactorDetail(
                factor="condition",
                impact="increases" if condition_adjustment > 1 else "decreases",
                weight=0.10,
                description="Based on vehicle specifications and photos"
            )
        ]
        
        # Mock market comparison
        market_comparison = {
            "similar_vehicles_avg_price": int(recommended_price * random.uniform(0.95, 1.05)),
            "market_trend": random.choice(["stable", "increasing", "decreasing"]),
            "total_similar_listings": random.randint(10, 50),
            "price_percentile": random.randint(40, 60)
        }
        
        # Confidence score (higher for newer vehicles with lower mileage)
        confidence_score = 0.80
        if vehicle_age < 3:
            confidence_score += 0.10
        if vehicle.kilometers_driven < 30000:
            confidence_score += 0.05
        confidence_score = min(confidence_score, 0.95)
        
        # Store price recommendation in database
        self._store_price_recommendation(
            vehicle_id=vehicle_id,
            recommended_price=recommended_price,
            price_range_min=price_range_min,
            price_range_max=price_range_max,
            confidence_score=confidence_score,
            factors=factors
        )
        
        # Return mock response
        return PriceRecommendationResponse(
            is_mock=True,
            vehicle_id=vehicle_id,
            recommended_price=recommended_price,
            price_range_min=price_range_min,
            price_range_max=price_range_max,
            confidence_score=round(confidence_score, 2),
            factors=factors,
            market_comparison=market_comparison,
            processing_time_ms=random.randint(1500, 3000)
        )

    def _recommend_price_groq(self, vehicle: Vehicle) -> PriceRecommendationResponse:
        """Generate grounded used-car price recommendation in INR using Groq JSON mode."""
        groq = self._get_groq()
        groq.ensure_configured()

        base_price_int = max(10000, int(float(vehicle.selling_price)))
        peer_stats = (
            self.db.query(
                func.count(Vehicle.id),
                func.avg(Vehicle.selling_price),
                func.min(Vehicle.selling_price),
                func.max(Vehicle.selling_price),
            )
            .filter(Vehicle.listing_status == ListingStatus.ACTIVE, Vehicle.brand == vehicle.brand)
            .first()
        )
        peer_count = int(peer_stats[0] or 0) if peer_stats else 0
        peer_avg = int(float(peer_stats[1])) if peer_stats and peer_stats[1] else base_price_int

        latest_cond = (
            self.db.query(VehicleConditionReport)
            .filter(VehicleConditionReport.vehicle_id == vehicle.id)
            .order_by(VehicleConditionReport.processed_at.desc())
            .first()
        )
        cond_score = latest_cond.condition_score if latest_cond else None

        prompt = (
            "Estimate a fair INR selling price range for this Indian used car and respond ONLY as valid JSON:\n"
            "{\n"
            '  "recommended_price": int,\n'
            '  "price_range_min": int,\n'
            '  "price_range_max": int,\n'
            '  "confidence_score": float (0.0 to 1.0),\n'
            '  "factors": [{"factor": string, "impact": "increases"|"decreases"|"neutral", "weight": float (0.0 to 1.0), "description": string}],\n'
            '  "market_comparison": {"similar_vehicles_avg_price": int, "market_trend": "stable"|"increasing"|"decreasing", "total_similar_listings": int}\n'
            "}\n"
            f"Vehicle: {vehicle.manufacturing_year} {vehicle.brand} {vehicle.model} ({vehicle.variant or 'Standard'}), "
            f"fuel={vehicle.fuel_type}, transmission={vehicle.transmission}, km={vehicle.kilometers_driven}, "
            f"owners={vehicle.num_owners}, location={vehicle.location}, asking_price_inr={base_price_int}, "
            f"condition_score={cond_score}, active_same_brand_count={peer_count}, active_same_brand_avg_inr={peer_avg}."
        )
        result, elapsed_ms = groq.chat_json(messages=[{"role": "user", "content": prompt}])

        recommended_price = self._coerce_int(result.get("recommended_price"), base_price_int, min_val=10000)
        range_min = self._coerce_int(result.get("price_range_min"), int(recommended_price * 0.9), min_val=10000)
        range_max = self._coerce_int(result.get("price_range_max"), int(recommended_price * 1.1), min_val=10000)
        if range_min > recommended_price:
            range_min = int(recommended_price * 0.9)
        if range_max < recommended_price:
            range_max = int(recommended_price * 1.1)

        confidence_score = round(self._clamp_float(result.get("confidence_score"), 0.0, 1.0, 0.82), 2)

        factors: List[PriceFactorDetail] = []
        for item in result.get("factors") or []:
            if isinstance(item, dict) and item.get("factor") and item.get("description"):
                impact = str(item.get("impact", "neutral")).lower()
                if impact not in {"increases", "decreases", "neutral"}:
                    impact = "neutral"
                factors.append(
                    PriceFactorDetail(
                        factor=str(item["factor"]),
                        impact=impact,
                        weight=round(self._clamp_float(item.get("weight"), 0.0, 1.0, 0.2), 2),
                        description=str(item["description"]),
                    )
                )
        if not factors:
            factors.append(
                PriceFactorDetail(
                    factor="market_valuation",
                    impact="neutral",
                    weight=1.0,
                    description=f"Evaluated {vehicle.manufacturing_year} {vehicle.brand} {vehicle.model} market baseline",
                )
            )

        raw_mkt = result.get("market_comparison") if isinstance(result.get("market_comparison"), dict) else {}
        market_comparison = {
            "similar_vehicles_avg_price": self._coerce_int(raw_mkt.get("similar_vehicles_avg_price"), peer_avg, min_val=10000),
            "market_trend": str(raw_mkt.get("market_trend", "stable")),
            "total_similar_listings": self._coerce_int(raw_mkt.get("total_similar_listings"), peer_count, min_val=0),
        }

        self._store_price_recommendation(
            vehicle_id=vehicle.id,
            recommended_price=recommended_price,
            price_range_min=range_min,
            price_range_max=range_max,
            confidence_score=confidence_score,
            factors=factors,
        )

        return PriceRecommendationResponse(
            is_mock=False,
            vehicle_id=vehicle.id,
            recommended_price=recommended_price,
            price_range_min=range_min,
            price_range_max=range_max,
            confidence_score=confidence_score,
            factors=factors,
            market_comparison=market_comparison,
            processing_time_ms=elapsed_ms,
        )
    
    def _store_price_recommendation(
        self,
        vehicle_id: int,
        recommended_price: int,
        price_range_min: int,
        price_range_max: int,
        confidence_score: float,
        factors: List[PriceFactorDetail]
    ):
        """Store price recommendation in database"""
        recommendation = PriceRecommendation(
            vehicle_id=vehicle_id,
            recommended_price=recommended_price,
            price_range_min=price_range_min,
            price_range_max=price_range_max,
            factors=json.dumps([f.model_dump() for f in factors]),
            confidence_score=round(confidence_score, 2),
            generated_at=datetime.now(timezone.utc).replace(tzinfo=None)
        )
        
        self.db.add(recommendation)
        self.db.commit()
    
    # ========================================================================
    # VEHICLE COMPARISON
    # ========================================================================
    
    def compare_vehicles(
        self,
        vehicle_ids: List[int],
        buyer_id: Optional[int] = None,
    ) -> VehicleComparisonResponse:
        """
        Mock vehicle comparison with AI-generated insights.
        
        Args:
            vehicle_ids: List of 2-5 vehicle IDs to compare
            
        Returns:
            VehicleComparisonResponse with mock data
            
        Raises:
            HTTPException: If vehicles not found or invalid count
        """
        if len(vehicle_ids) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least 2 vehicles required for comparison"
            )
        
        if len(vehicle_ids) > 5:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Maximum 5 vehicles allowed for comparison"
            )
        
        # Get vehicles
        vehicles = self.db.query(Vehicle).filter(
            and_(
                Vehicle.id.in_(vehicle_ids),
                Vehicle.listing_status == ListingStatus.ACTIVE
            )
        ).all()
        
        if len(vehicles) != len(vehicle_ids):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more vehicles not found or not active"
            )
        
        if not settings.USE_MOCK_AI:
            return self._compare_vehicles_groq(vehicles=vehicles, vehicle_ids=vehicle_ids, buyer_id=buyer_id)

        # Build comparison items
        comparison_items = []
        for vehicle in vehicles:
            # Get condition score if available
            condition_report = self.db.query(VehicleConditionReport).filter(
                VehicleConditionReport.vehicle_id == vehicle.id
            ).order_by(VehicleConditionReport.processed_at.desc()).first()
            
            condition_score = condition_report.condition_score if condition_report else None
            
            # Generate mock pros and cons
            pros = []
            cons = []
            
            # Pros based on features
            if vehicle.kilometers_driven < 30000:
                pros.append("Low mileage")
            if datetime.now().year - vehicle.manufacturing_year <= 3:
                pros.append("Recent model")
            if vehicle.fuel_type in ["ELECTRIC", "HYBRID"]:
                pros.append("Eco-friendly fuel type")
            if vehicle.transmission == "AUTOMATIC":
                pros.append("Automatic transmission")
            
            # Cons based on features
            if vehicle.kilometers_driven > 100000:
                cons.append("High mileage")
            if datetime.now().year - vehicle.manufacturing_year > 7:
                cons.append("Older model")
            if vehicle.num_owners > 2:
                cons.append(f"Multiple previous owners ({vehicle.num_owners})")
            if vehicle.transmission == "MANUAL":
                cons.append("Manual transmission")
            
            # Ensure at least some pros/cons
            if not pros:
                pros.append("Good overall value")
            if not cons:
                cons.append("Minor wear and tear expected")
            
            comparison_items.append(VehicleComparisonItem(
                vehicle_id=vehicle.id,
                brand=vehicle.brand,
                model=vehicle.model,
                year=vehicle.manufacturing_year,
                price=vehicle.selling_price,
                kilometers=vehicle.kilometers_driven,
                fuel_type=vehicle.fuel_type,
                transmission=vehicle.transmission,
                condition_score=condition_score,
                pros=pros,
                cons=cons
            ))
        
        # Determine best value and best condition
        best_value_id = min(comparison_items, key=lambda x: x.price / (101 - x.year)).vehicle_id
        best_condition_id = (
            max(
                [item for item in comparison_items if item.condition_score],
                key=lambda x: x.condition_score
            ).vehicle_id
            if any(item.condition_score for item in comparison_items)
            else comparison_items[0].vehicle_id
        )
        
        # Generate AI summary
        summary = self._generate_comparison_summary(comparison_items, best_value_id, best_condition_id)
        
        # Generate recommendations
        recommendations = self._generate_comparison_recommendations(comparison_items, best_value_id)
        
        # Persist comparison history for buyer
        if buyer_id:
            comparison_record = VehicleComparison(
                buyer_id=buyer_id,
                comparison_data=json.dumps({
                    "vehicle_ids": vehicle_ids,
                    "best_value": best_value_id,
                    "best_condition": best_condition_id,
                }),
                created_at=datetime.now(timezone.utc).replace(tzinfo=None),
            )
            self.db.add(comparison_record)
            self.db.commit()

        # Return mock response
        return VehicleComparisonResponse(
            is_mock=True,
            vehicles=comparison_items,
            best_value=best_value_id,
            best_condition=best_condition_id,
            summary=summary,
            recommendations=recommendations,
            processing_time_ms=random.randint(2500, 4500)
        )

    def _compare_vehicles_groq(
        self,
        vehicles: List[Vehicle],
        vehicle_ids: List[int],
        buyer_id: Optional[int] = None,
    ) -> VehicleComparisonResponse:
        """Compare 2-5 active vehicles using Groq JSON reasoning."""
        groq = self._get_groq()
        groq.ensure_configured()

        specs_payload: List[Dict[str, Any]] = []
        condition_by_vid: Dict[int, Optional[float]] = {}
        for v in vehicles:
            report = (
                self.db.query(VehicleConditionReport)
                .filter(VehicleConditionReport.vehicle_id == v.id)
                .order_by(VehicleConditionReport.processed_at.desc())
                .first()
            )
            score = report.condition_score if report else None
            condition_by_vid[v.id] = score
            specs_payload.append({
                "vehicle_id": v.id,
                "brand": v.brand,
                "model": v.model,
                "variant": v.variant,
                "year": v.manufacturing_year,
                "price_inr": int(float(v.selling_price)),
                "kilometers": v.kilometers_driven,
                "fuel_type": v.fuel_type,
                "transmission": v.transmission,
                "num_owners": v.num_owners,
                "location": v.location,
                "condition_score": score,
            })

        prompt = (
            "Compare these vehicles for a buyer and respond ONLY as valid JSON:\n"
            "{\n"
            '  "vehicles": [{"vehicle_id": int, "pros": [string], "cons": [string]}],\n'
            '  "best_value": int,\n'
            '  "best_condition": int,\n'
            '  "summary": string,\n'
            '  "recommendations": [string]\n'
            "}\n"
            f"Vehicles: {json.dumps(specs_payload)}"
        )
        result, elapsed_ms = groq.chat_json(messages=[{"role": "user", "content": prompt}])

        ai_by_id: Dict[int, Dict[str, Any]] = {}
        for entry in result.get("vehicles") or []:
            if isinstance(entry, dict) and entry.get("vehicle_id") is not None:
                try:
                    ai_by_id[int(entry["vehicle_id"])] = entry
                except (TypeError, ValueError):
                    continue

        comparison_items: List[VehicleComparisonItem] = []
        for v in vehicles:
            ai_entry = ai_by_id.get(v.id, {})
            pros = [str(p) for p in (ai_entry.get("pros") or []) if str(p).strip()] or ["Competitive specs for segment"]
            cons = [str(c) for c in (ai_entry.get("cons") or []) if str(c).strip()] or ["Verify service history in person"]
            comparison_items.append(
                VehicleComparisonItem(
                    vehicle_id=v.id,
                    brand=v.brand,
                    model=v.model,
                    year=v.manufacturing_year,
                    price=int(float(v.selling_price)),
                    kilometers=v.kilometers_driven,
                    fuel_type=v.fuel_type,
                    transmission=v.transmission,
                    condition_score=condition_by_vid.get(v.id),
                    pros=pros,
                    cons=cons,
                )
            )

        valid_ids = {v.id for v in vehicles}
        fallback_best_value = min(comparison_items, key=lambda x: x.price / max(1, (101 - x.year))).vehicle_id
        fallback_best_cond = (
            max([i for i in comparison_items if i.condition_score], key=lambda x: x.condition_score).vehicle_id
            if any(i.condition_score for i in comparison_items)
            else comparison_items[0].vehicle_id
        )

        raw_bv = result.get("best_value")
        raw_bc = result.get("best_condition")
        best_value_id = int(raw_bv) if isinstance(raw_bv, (int, float)) and int(raw_bv) in valid_ids else fallback_best_value
        best_condition_id = int(raw_bc) if isinstance(raw_bc, (int, float)) and int(raw_bc) in valid_ids else fallback_best_cond

        summary = self._opt_str(result.get("summary")) or self._generate_comparison_summary(
            comparison_items, best_value_id, best_condition_id
        )
        recommendations = [str(r) for r in (result.get("recommendations") or []) if str(r).strip()]
        if not recommendations:
            recommendations = self._generate_comparison_recommendations(comparison_items, best_value_id)

        if buyer_id:
            self.db.add(
                VehicleComparison(
                    buyer_id=buyer_id,
                    comparison_data=json.dumps({
                        "vehicle_ids": vehicle_ids,
                        "best_value": best_value_id,
                        "best_condition": best_condition_id,
                    }),
                    created_at=datetime.now(timezone.utc).replace(tzinfo=None),
                )
            )
            self.db.commit()

        return VehicleComparisonResponse(
            is_mock=False,
            vehicles=comparison_items,
            best_value=best_value_id,
            best_condition=best_condition_id,
            summary=summary,
            recommendations=recommendations,
            processing_time_ms=elapsed_ms,
        )
    
    def _generate_comparison_summary(
        self,
        items: List[VehicleComparisonItem],
        best_value_id: int,
        best_condition_id: int
    ) -> str:
        """Generate AI-style comparison summary"""
        best_value = next(item for item in items if item.vehicle_id == best_value_id)
        
        summary = (
            f"Among the {len(items)} vehicles compared, "
            f"Vehicle {best_value_id} ({best_value.brand} {best_value.model}) "
            f"offers the best value for money at ₹{best_value.price:,}. "
        )
        
        if best_value_id == best_condition_id:
            summary += "It also has the best overall condition. "
        else:
            best_condition = next(item for item in items if item.vehicle_id == best_condition_id)
            summary += (
                f"Vehicle {best_condition_id} ({best_condition.brand} {best_condition.model}) "
                f"has the best condition score. "
            )
        
        # Add age comparison
        newest = min(items, key=lambda x: datetime.now().year - x.year)
        summary += (
            f"The newest vehicle is the {newest.year} {newest.brand} {newest.model}. "
        )
        
        return summary
    
    def _generate_comparison_recommendations(
        self,
        items: List[VehicleComparisonItem],
        best_value_id: int
    ) -> List[str]:
        """Generate purchase recommendations"""
        recommendations = []
        
        best_value = next(item for item in items if item.vehicle_id == best_value_id)
        
        recommendations.append(
            f"Vehicle {best_value_id} ({best_value.brand} {best_value.model}) "
            f"is recommended for buyers seeking the best value"
        )
        
        # Find automatic transmission option
        auto_vehicles = [item for item in items if item.transmission == "AUTOMATIC"]
        if auto_vehicles and auto_vehicles[0].vehicle_id != best_value_id:
            auto = auto_vehicles[0]
            recommendations.append(
                f"Consider Vehicle {auto.vehicle_id} ({auto.brand} {auto.model}) "
                f"if automatic transmission is a priority"
            )
        
        # Find low mileage option
        low_mileage = min(items, key=lambda x: x.kilometers)
        if low_mileage.vehicle_id != best_value_id:
            recommendations.append(
                f"Vehicle {low_mileage.vehicle_id} has the lowest mileage "
                f"at {low_mileage.kilometers:,} km"
            )
        
        return recommendations
