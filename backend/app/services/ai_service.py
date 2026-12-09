"""
AI Service
Mock implementations for AI-powered features.
All services return is_mock=True to clearly indicate simulated data.
"""

from sqlalchemy.orm import Session
from sqlalchemy import and_
from typing import List, Optional
from datetime import datetime
import random

from app.models.vehicle import Vehicle, ListingStatus
from app.models.document import VehicleDocument, DocumentVerification, DocumentVerificationStatus
from app.models.ai_integration import VehicleConditionReport, PriceRecommendation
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
from fastapi import HTTPException, status


class AIService:
    """
    AI Service with mock implementations.
    
    IMPORTANT: All methods return is_mock=True to indicate simulated data.
    In production, replace with actual AI service calls.
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    # ========================================================================
    # DOCUMENT VERIFICATION
    # ========================================================================
    
    def verify_document(
        self,
        document_id: int,
        vehicle_id: int
    ) -> DocumentVerificationResponse:
        """
        Mock document verification using AI.
        Simulates OCR extraction and verification.
        
        Args:
            document_id: ID of document to verify
            vehicle_id: ID of associated vehicle
            
        Returns:
            DocumentVerificationResponse with mock data
            
        Raises:
            HTTPException: If document or vehicle not found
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
        
        # Get vehicle
        vehicle = self.db.query(Vehicle).filter(
            Vehicle.id == vehicle_id
        ).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found"
            )
        
        # Generate mock extracted data
        extracted_data = ExtractedDocumentData(
            registration_number=vehicle.registration_number,
            owner_name=f"Mock Owner {vehicle_id}",
            vehicle_make=vehicle.brand,
            vehicle_model=vehicle.model,
            registration_date=f"{vehicle.registration_year}-01-15",
            engine_number=f"ENG{random.randint(100000, 999999)}",
            chassis_number=f"CHS{random.randint(100000, 999999)}",
            fuel_type=vehicle.fuel_type.value
        )
        
        # Randomly determine verification status (90% verified)
        is_verified = random.random() < 0.9
        verification_status = (
            VerificationStatus.VERIFIED if is_verified 
            else VerificationStatus.NEEDS_REVIEW
        )
        
        # Generate mock issues (10% chance)
        issues = []
        if not is_verified:
            issues.append(DocumentVerificationIssue(
                issue_type="needs_review",
                description="Mock issue: Document quality needs manual review",
                severity="medium"
            ))
        
        # Generate mock confidence score (high for verified, lower for needs review)
        confidence_score = random.uniform(0.85, 0.98) if is_verified else random.uniform(0.60, 0.75)
        
        # Store verification result in database
        self._store_verification_result(
            document_id=document_id,
            vehicle_id=vehicle_id,
            verification_status=verification_status,
            confidence_score=confidence_score,
            extracted_data=extracted_data,
            issues=issues
        )
        
        # Return mock response
        return DocumentVerificationResponse(
            is_mock=True,
            document_id=document_id,
            vehicle_id=vehicle_id,
            verification_status=verification_status,
            confidence_score=round(confidence_score, 2),
            extracted_data=extracted_data,
            issues_found=issues,
            processing_time_ms=random.randint(1000, 2500)
        )
    
    def _store_verification_result(
        self,
        document_id: int,
        vehicle_id: int,
        verification_status: VerificationStatus,
        confidence_score: float,
        extracted_data: ExtractedDocumentData,
        issues: List[DocumentVerificationIssue]
    ):
        """Store verification result in database"""
        # Map schema status to model status
        status_mapping = {
            VerificationStatus.VERIFIED: DocumentVerificationStatus.VERIFIED,
            VerificationStatus.REJECTED: DocumentVerificationStatus.REJECTED,
            VerificationStatus.SUSPICIOUS: DocumentVerificationStatus.REJECTED,
            VerificationStatus.NEEDS_REVIEW: DocumentVerificationStatus.PENDING,
        }
        
        verification = DocumentVerification(
            vehicle_document_id=document_id,
            vehicle_id=vehicle_id,
            verification_type="AI_OCR_VERIFICATION",
            extracted_data=extracted_data.model_dump(),
            verification_status=status_mapping[verification_status],
            confidence_score=confidence_score,
            issues_found=[issue.model_dump() for issue in issues],
            processed_at=datetime.utcnow()
        )
        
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
        vehicle_id: int
    ) -> ConditionAssessmentResponse:
        """
        Mock vehicle condition assessment using AI image analysis.
        Simulates damage detection and condition scoring.
        
        Args:
            vehicle_id: ID of vehicle to assess
            
        Returns:
            ConditionAssessmentResponse with mock data
            
        Raises:
            HTTPException: If vehicle not found
        """
        # Get vehicle
        vehicle = self.db.query(Vehicle).filter(
            Vehicle.id == vehicle_id
        ).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found"
            )
        
        # Generate mock condition score (60-95)
        condition_score = random.uniform(60.0, 95.0)
        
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
            damage_details=[d.model_dump() for d in damage_details],
            recommendations=recommendations,
            processed_at=datetime.utcnow()
        )
        
        self.db.add(report)
        self.db.commit()
    
    # ========================================================================
    # PRICE RECOMMENDATION
    # ========================================================================
    
    def recommend_price(
        self,
        vehicle_id: int
    ) -> PriceRecommendationResponse:
        """
        Mock price recommendation using AI market analysis.
        Simulates pricing based on vehicle data and market trends.
        
        Args:
            vehicle_id: ID of vehicle
            
        Returns:
            PriceRecommendationResponse with mock data
            
        Raises:
            HTTPException: If vehicle not found
        """
        # Get vehicle
        vehicle = self.db.query(Vehicle).filter(
            Vehicle.id == vehicle_id
        ).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found"
            )
        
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
        recommended_price = int(base_price * age_adjustment * mileage_adjustment * condition_adjustment)
        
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
                description=f"{vehicle.fuel_type.value} vehicles have stable demand"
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
            factors=[f.model_dump() for f in factors],
            confidence_score=confidence_score,
            generated_at=datetime.utcnow()
        )
        
        self.db.add(recommendation)
        self.db.commit()
    
    # ========================================================================
    # VEHICLE COMPARISON
    # ========================================================================
    
    def compare_vehicles(
        self,
        vehicle_ids: List[int]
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
            if vehicle.fuel_type.value in ["ELECTRIC", "HYBRID"]:
                pros.append("Eco-friendly fuel type")
            if vehicle.transmission.value == "AUTOMATIC":
                pros.append("Automatic transmission")
            
            # Cons based on features
            if vehicle.kilometers_driven > 100000:
                cons.append("High mileage")
            if datetime.now().year - vehicle.manufacturing_year > 7:
                cons.append("Older model")
            if vehicle.num_owners > 2:
                cons.append(f"Multiple previous owners ({vehicle.num_owners})")
            if vehicle.transmission.value == "MANUAL":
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
                fuel_type=vehicle.fuel_type.value,
                transmission=vehicle.transmission.value,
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
