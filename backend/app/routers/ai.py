"""
AI Integration Router
Endpoints for AI-powered features with mock implementations.
"""

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from typing import List, Optional

from app.core.dependencies import get_db, require_seller, require_buyer, get_current_user
from app.models.user import User
from app.services.ai_service import AIService
from app.schemas.ai import (
    DocumentVerificationResponse,
    ConditionAssessmentResponse,
    PriceRecommendationResponse,
    VehicleComparisonRequest,
    VehicleComparisonResponse,
    VerificationStatusResponse,
)
from app.schemas.search import NaturalLanguageSearchRequest, SortBy


router = APIRouter(prefix="/ai", tags=["AI Integration"])


@router.post(
    "/verify-document/{document_id}",
    response_model=DocumentVerificationResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify document using AI",
    description="""
    Trigger AI-powered document verification with OCR and validation.
    
    **Mock Implementation**: Returns simulated AI results with is_mock=True.
    - 90% chance of successful verification
    - 10% chance of needs_review status
    - Extracts mock data from document
    - Stores result in document_verification table
    
    **Authorization**: Seller only (can verify own documents)
    
    **Real Implementation**: Would call actual AI service for:
    - OCR text extraction
    - Document classification
    - Data validation
    - Fraud detection
    """,
    responses={
        200: {
            "description": "Document verified successfully (mock)",
            "content": {
                "application/json": {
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
                        "processing_time_ms": 1250
                    }
                }
            }
        },
        404: {"description": "Document or vehicle not found"},
        403: {"description": "Not authorized to verify this document"}
    }
)
async def verify_document(
    document_id: int,
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_seller)
):
    """Verify document using AI (mock implementation). Restricted to vehicle owner."""
    ai_service = AIService(db)
    return ai_service.verify_document(
        document_id=document_id,
        vehicle_id=vehicle_id,
        user_id=current_user.id,
        user_role=current_user.role,
    )


@router.post(
    "/assess-condition/{vehicle_id}",
    response_model=ConditionAssessmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Assess vehicle condition using AI",
    description="""
    Trigger AI-powered vehicle condition assessment from images.
    
    **Mock Implementation**: Returns simulated condition analysis with is_mock=True.
    - Generates condition score (60-95)
    - 40% chance of detecting minor damage
    - Provides repair cost estimates
    - Stores result in vehicle_condition_reports table
    
    **Authorization**: Seller only (can assess own vehicles)
    
    **Real Implementation**: Would use computer vision for:
    - Damage detection (scratches, dents, rust)
    - Paint condition analysis
    - Interior/exterior assessment
    - Repair cost estimation
    """,
    responses={
        200: {
            "description": "Vehicle condition assessed successfully (mock)",
            "content": {
                "application/json": {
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
                        "processing_time_ms": 2340
                    }
                }
            }
        },
        404: {"description": "Vehicle not found"},
        403: {"description": "Not authorized to assess this vehicle"}
    }
)
async def assess_vehicle_condition(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_seller)
):
    """Assess vehicle condition using AI (mock implementation). Restricted to vehicle owner."""
    ai_service = AIService(db)
    return ai_service.assess_vehicle_condition(
        vehicle_id=vehicle_id,
        user_id=current_user.id,
        user_role=current_user.role,
    )


@router.post(
    "/recommend-price/{vehicle_id}",
    response_model=PriceRecommendationResponse,
    status_code=status.HTTP_200_OK,
    summary="Get AI price recommendation",
    description="""
    Get AI-powered price recommendation based on market analysis.
    
    **Mock Implementation**: Returns simulated price analysis with is_mock=True.
    - Considers vehicle age, mileage, condition
    - Applies market adjustment factors
    - Provides price range (±10%)
    - Stores result in price_recommendations table
    
    **Authorization**: Seller only (for own vehicles)
    
    **Real Implementation**: Would use ML models trained on:
    - Historical sale prices
    - Current market listings
    - Regional demand patterns
    - Seasonal trends
    """,
    responses={
        200: {
            "description": "Price recommendation generated successfully (mock)",
            "content": {
                "application/json": {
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
                            }
                        ],
                        "market_comparison": {
                            "similar_vehicles_avg_price": 455000,
                            "market_trend": "stable"
                        },
                        "processing_time_ms": 1890
                    }
                }
            }
        },
        404: {"description": "Vehicle not found"},
        403: {"description": "Not authorized to get price for this vehicle"}
    }
)
async def recommend_price(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_seller)
):
    """Get AI price recommendation (mock implementation). Restricted to vehicle owner."""
    ai_service = AIService(db)
    return ai_service.recommend_price(
        vehicle_id=vehicle_id,
        user_id=current_user.id,
        user_role=current_user.role,
    )


@router.post(
    "/compare-vehicles",
    response_model=VehicleComparisonResponse,
    status_code=status.HTTP_200_OK,
    summary="Compare multiple vehicles with AI insights",
    description="""
    Generate AI-powered comparison of 2-5 vehicles.
    
    **Mock Implementation**: Returns simulated comparison with is_mock=True.
    - Analyzes specs, pricing, condition
    - Identifies best value and best condition
    - Generates AI summary and recommendations
    - Lists pros/cons for each vehicle
    
    **Authorization**: Buyer only (for purchase decision support)
    
    **Real Implementation**: Would use NLP for:
    - Feature extraction and analysis
    - Value-for-money scoring
    - Natural language summary generation
    - Personalized recommendations
    """,
    responses={
        200: {
            "description": "Vehicle comparison generated successfully (mock)",
            "content": {
                "application/json": {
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
                            "Vehicle 123 (Swift) is recommended for buyers seeking reliability"
                        ],
                        "processing_time_ms": 3210
                    }
                }
            }
        },
        400: {"description": "Invalid request (need 2-5 vehicles)"},
        404: {"description": "One or more vehicles not found"}
    }
)
async def compare_vehicles(
    request: VehicleComparisonRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_buyer)
):
    """Compare vehicles with AI insights (mock implementation) and persist comparison history."""
    ai_service = AIService(db)
    buyer_id = current_user.buyer_profile.id if current_user.buyer_profile else None
    return ai_service.compare_vehicles(vehicle_ids=request.vehicle_ids, buyer_id=buyer_id)


@router.post(
    "/natural-language-search",
    status_code=status.HTTP_200_OK,
    summary="AI natural language search interpretation",
    description="Convert natural language vehicle queries into structured filters and search ACTIVE vehicles."
)
async def ai_natural_language_search(
    request: Optional[NaturalLanguageSearchRequest] = Body(None),
    query: Optional[str] = Query(None, min_length=1, max_length=500),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """Interpret natural-language vehicle search prompt (body or query param) and return listings."""
    from app.services.search_service import SearchService

    raw_query = request.query if request else query
    if not raw_query or not raw_query.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A natural-language 'query' string is required.",
        )

    return SearchService(db).natural_language_search(
        query_text=raw_query,
        sort_by=request.sort_by if request else SortBy.RELEVANT,
        page=request.page if request else page,
        page_size=request.page_size if request else page_size,
    )


@router.get(
    "/verification-status/{document_id}",
    response_model=VerificationStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get document verification status",
    description="""
    Retrieve the verification status of a previously verified document.
    
    **Authorization**: Authenticated users (seller, buyer, admin)
    
    Returns verification details if document has been processed, otherwise
    returns has_verification=False.
    """,
    responses={
        200: {
            "description": "Verification status retrieved successfully",
            "content": {
                "application/json": {
                    "example": {
                        "document_id": 1,
                        "vehicle_id": 123,
                        "verification_status": "VERIFIED",
                        "confidence_score": 0.92,
                        "has_verification": True,
                        "processed_at": "2026-12-09T10:30:00Z"
                    }
                }
            }
        },
        404: {"description": "Document not found"}
    }
)
async def get_verification_status(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get verification status for a document.
    
    **Student Interview Explanation**:
    - "This endpoint checks if a document has been verified by AI"
    - "Returns verification status and confidence score if available"
    - "Used by admin dashboard to show which documents need manual review"
    - "Buyers can see verification status before contacting sellers"
    """
    ai_service = AIService(db)
    return ai_service.get_verification_status(document_id=document_id)
