"""
AI Integration Schemas
Schemas for AI service requests and responses.
All AI services return is_mock=True to indicate mock data.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


# ============================================================================
# ENUMS
# ============================================================================

class DocumentVerificationStatus(str, Enum):
    """Document verification result status"""
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"
    SUSPICIOUS = "SUSPICIOUS"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class VehicleConditionRating(str, Enum):
    """Overall vehicle condition rating"""
    EXCELLENT = "EXCELLENT"
    GOOD = "GOOD"
    FAIR = "FAIR"
    POOR = "POOR"


# ============================================================================
# DOCUMENT VERIFICATION SCHEMAS
# ============================================================================

class ExtractedDocumentData(BaseModel):
    """Data extracted from document via OCR"""
    registration_number: Optional[str] = Field(None, description="Vehicle registration number")
    owner_name: Optional[str] = Field(None, description="Owner name from document")
    vehicle_make: Optional[str] = Field(None, description="Vehicle make/brand")
    vehicle_model: Optional[str] = Field(None, description="Vehicle model")
    registration_date: Optional[str] = Field(None, description="Registration date")
    engine_number: Optional[str] = Field(None, description="Engine number")
    chassis_number: Optional[str] = Field(None, description="Chassis number")
    fuel_type: Optional[str] = Field(None, description="Fuel type")
    
    class Config:
        json_schema_extra = {
            "example": {
                "registration_number": "MH12AB1234",
                "owner_name": "John Doe",
                "vehicle_make": "Maruti Suzuki",
                "vehicle_model": "Swift",
                "registration_date": "2018-05-15",
                "engine_number": "ENG123456",
                "chassis_number": "CHS789012",
                "fuel_type": "PETROL"
            }
        }


class DocumentVerificationIssue(BaseModel):
    """Issue found during verification"""
    issue_type: str = Field(..., description="Type of issue (e.g., 'mismatch', 'missing_field', 'suspicious')")
    description: str = Field(..., description="Human-readable description of the issue")
    severity: str = Field(..., description="Issue severity: 'low', 'medium', 'high'")
    
    class Config:
        json_schema_extra = {
            "example": {
                "issue_type": "mismatch",
                "description": "Vehicle model in document doesn't match listing",
                "severity": "high"
            }
        }


class DocumentVerificationResponse(BaseModel):
    """Response from document verification AI service"""
    is_mock: bool = Field(..., description="Indicates if this is mock data (always True in Phase 10)")
    document_id: int = Field(..., description="ID of verified document")
    vehicle_id: int = Field(..., description="ID of associated vehicle")
    verification_status: DocumentVerificationStatus = Field(..., description="Verification result")
    confidence_score: float = Field(..., ge=0.0, le=1.0, description="Confidence score (0-1)")
    extracted_data: ExtractedDocumentData = Field(..., description="Data extracted from document")
    issues_found: List[DocumentVerificationIssue] = Field(default_factory=list, description="Issues detected")
    processing_time_ms: int = Field(..., description="Processing time in milliseconds")
    processed_at: datetime = Field(default_factory=datetime.utcnow, description="Processing timestamp")
    
    class Config:
        json_schema_extra = {
            "example": {
                "is_mock": True,
                "document_id": 1,
                "vehicle_id": 123,
                "verification_status": "VERIFIED",
                "confidence_score": 0.92,
                "extracted_data": {
                    "registration_number": "MH12AB1234",
                    "owner_name": "John Doe",
                    "vehicle_make": "Maruti Suzuki",
                    "vehicle_model": "Swift"
                },
                "issues_found": [],
                "processing_time_ms": 1250,
                "processed_at": "2026-12-09T10:30:00Z"
            }
        }


# ============================================================================
# CONDITION ASSESSMENT SCHEMAS
# ============================================================================

class DamageDetail(BaseModel):
    """Details of detected damage"""
    location: str = Field(..., description="Location of damage (e.g., 'front bumper', 'driver door')")
    damage_type: str = Field(..., description="Type of damage (e.g., 'scratch', 'dent', 'rust')")
    severity: str = Field(..., description="Severity: 'minor', 'moderate', 'major'")
    estimated_repair_cost: Optional[int] = Field(None, description="Estimated repair cost in INR")
    
    class Config:
        json_schema_extra = {
            "example": {
                "location": "front bumper",
                "damage_type": "scratch",
                "severity": "minor",
                "estimated_repair_cost": 2000
            }
        }


class ConditionAssessmentResponse(BaseModel):
    """Response from vehicle condition assessment AI service"""
    is_mock: bool = Field(..., description="Indicates if this is mock data (always True in Phase 10)")
    vehicle_id: int = Field(..., description="ID of assessed vehicle")
    overall_condition: VehicleConditionRating = Field(..., description="Overall condition rating")
    condition_score: float = Field(..., ge=0.0, le=100.0, description="Numerical condition score (0-100)")
    damage_detected: bool = Field(..., description="Whether any damage was detected")
    damage_details: List[DamageDetail] = Field(default_factory=list, description="Details of detected damage")
    recommendations: List[str] = Field(default_factory=list, description="Recommendations for seller/buyer")
    total_repair_estimate: Optional[int] = Field(None, description="Total estimated repair cost in INR")
    processing_time_ms: int = Field(..., description="Processing time in milliseconds")
    processed_at: datetime = Field(default_factory=datetime.utcnow, description="Processing timestamp")
    
    class Config:
        json_schema_extra = {
            "example": {
                "is_mock": True,
                "vehicle_id": 123,
                "overall_condition": "GOOD",
                "condition_score": 78.5,
                "damage_detected": True,
                "damage_details": [
                    {
                        "location": "front bumper",
                        "damage_type": "scratch",
                        "severity": "minor",
                        "estimated_repair_cost": 2000
                    }
                ],
                "recommendations": [
                    "Minor cosmetic repairs recommended",
                    "Overall mechanical condition is good"
                ],
                "total_repair_estimate": 2000,
                "processing_time_ms": 2340,
                "processed_at": "2026-12-09T10:30:00Z"
            }
        }


# ============================================================================
# PRICE RECOMMENDATION SCHEMAS
# ============================================================================

class PriceFactorDetail(BaseModel):
    """Factor affecting price recommendation"""
    factor: str = Field(..., description="Factor name (e.g., 'vehicle_age', 'condition', 'demand')")
    impact: str = Field(..., description="Impact: 'increases', 'decreases', 'neutral'")
    weight: float = Field(..., ge=0.0, le=1.0, description="Factor weight (0-1)")
    description: str = Field(..., description="Human-readable explanation")
    
    class Config:
        json_schema_extra = {
            "example": {
                "factor": "vehicle_age",
                "impact": "decreases",
                "weight": 0.3,
                "description": "Vehicle is 5 years old, reducing value by 30%"
            }
        }


class PriceRecommendationResponse(BaseModel):
    """Response from price recommendation AI service"""
    is_mock: bool = Field(..., description="Indicates if this is mock data (always True in Phase 10)")
    vehicle_id: int = Field(..., description="ID of vehicle")
    recommended_price: int = Field(..., description="Recommended selling price in INR")
    price_range_min: int = Field(..., description="Minimum recommended price in INR")
    price_range_max: int = Field(..., description="Maximum recommended price in INR")
    confidence_score: float = Field(..., ge=0.0, le=1.0, description="Confidence score (0-1)")
    factors: List[PriceFactorDetail] = Field(default_factory=list, description="Factors affecting price")
    market_comparison: Dict[str, Any] = Field(default_factory=dict, description="Market comparison data")
    processing_time_ms: int = Field(..., description="Processing time in milliseconds")
    generated_at: datetime = Field(default_factory=datetime.utcnow, description="Generation timestamp")
    
    class Config:
        json_schema_extra = {
            "example": {
                "is_mock": True,
                "vehicle_id": 123,
                "recommended_price": 450000,
                "price_range_min": 420000,
                "price_range_max": 480000,
                "confidence_score": 0.87,
                "factors": [
                    {
                        "factor": "vehicle_age",
                        "impact": "decreases",
                        "weight": 0.3,
                        "description": "Vehicle is 5 years old"
                    },
                    {
                        "factor": "condition",
                        "impact": "increases",
                        "weight": 0.25,
                        "description": "Good overall condition"
                    }
                ],
                "market_comparison": {
                    "similar_vehicles_avg_price": 455000,
                    "market_trend": "stable"
                },
                "processing_time_ms": 1890,
                "generated_at": "2026-12-09T10:30:00Z"
            }
        }


# ============================================================================
# VEHICLE COMPARISON SCHEMAS
# ============================================================================

class VehicleComparisonRequest(BaseModel):
    """Request to compare multiple vehicles"""
    vehicle_ids: List[int] = Field(..., min_length=2, max_length=5, description="2-5 vehicle IDs to compare")
    
    class Config:
        json_schema_extra = {
            "example": {
                "vehicle_ids": [123, 456, 789]
            }
        }


class VehicleComparisonItem(BaseModel):
    """Comparison data for a single vehicle"""
    vehicle_id: int = Field(..., description="Vehicle ID")
    brand: str = Field(..., description="Vehicle brand")
    model: str = Field(..., description="Vehicle model")
    year: int = Field(..., description="Manufacturing year")
    price: int = Field(..., description="Selling price in INR")
    kilometers: int = Field(..., description="Kilometers driven")
    fuel_type: str = Field(..., description="Fuel type")
    transmission: str = Field(..., description="Transmission type")
    condition_score: Optional[float] = Field(None, description="AI condition score if available")
    pros: List[str] = Field(default_factory=list, description="Pros of this vehicle")
    cons: List[str] = Field(default_factory=list, description="Cons of this vehicle")
    
    class Config:
        json_schema_extra = {
            "example": {
                "vehicle_id": 123,
                "brand": "Maruti Suzuki",
                "model": "Swift",
                "year": 2019,
                "price": 450000,
                "kilometers": 35000,
                "fuel_type": "PETROL",
                "transmission": "MANUAL",
                "condition_score": 78.5,
                "pros": ["Low mileage", "Good condition", "Popular model"],
                "cons": ["Manual transmission", "No sunroof"]
            }
        }


class VehicleComparisonResponse(BaseModel):
    """Response from vehicle comparison AI service"""
    is_mock: bool = Field(..., description="Indicates if this is mock data (always True in Phase 10)")
    vehicles: List[VehicleComparisonItem] = Field(..., description="Comparison data for each vehicle")
    best_value: Optional[int] = Field(None, description="Vehicle ID with best value for money")
    best_condition: Optional[int] = Field(None, description="Vehicle ID with best condition")
    summary: str = Field(..., description="AI-generated comparison summary")
    recommendations: List[str] = Field(default_factory=list, description="Purchase recommendations")
    processing_time_ms: int = Field(..., description="Processing time in milliseconds")
    generated_at: datetime = Field(default_factory=datetime.utcnow, description="Generation timestamp")
    
    class Config:
        json_schema_extra = {
            "example": {
                "is_mock": True,
                "vehicles": [
                    {
                        "vehicle_id": 123,
                        "brand": "Maruti Suzuki",
                        "model": "Swift",
                        "year": 2019,
                        "price": 450000,
                        "pros": ["Low mileage", "Good condition"],
                        "cons": ["Manual transmission"]
                    }
                ],
                "best_value": 123,
                "best_condition": 123,
                "summary": "Vehicle 123 offers the best balance of price, condition, and features.",
                "recommendations": [
                    "Vehicle 123 (Swift) is recommended for buyers seeking reliability",
                    "Consider vehicle 456 if automatic transmission is a priority"
                ],
                "processing_time_ms": 3210,
                "generated_at": "2026-12-09T10:30:00Z"
            }
        }


# ============================================================================
# VERIFICATION STATUS SCHEMA
# ============================================================================

class VerificationStatusResponse(BaseModel):
    """Status of document verification"""
    document_id: int = Field(..., description="Document ID")
    vehicle_id: int = Field(..., description="Vehicle ID")
    verification_status: Optional[DocumentVerificationStatus] = Field(None, description="Verification status if processed")
    confidence_score: Optional[float] = Field(None, description="Confidence score if processed")
    has_verification: bool = Field(..., description="Whether verification has been performed")
    processed_at: Optional[datetime] = Field(None, description="When verification was processed")
    
    class Config:
        json_schema_extra = {
            "example": {
                "document_id": 1,
                "vehicle_id": 123,
                "verification_status": "VERIFIED",
                "confidence_score": 0.92,
                "has_verification": True,
                "processed_at": "2026-12-09T10:30:00Z"
            }
        }
