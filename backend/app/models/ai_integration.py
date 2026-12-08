"""
AI Integration Models

Stores results from AI services:
- Vehicle condition assessment
- Price recommendations
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Numeric, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


class VehicleConditionReport(Base):
    """
    AI-generated vehicle condition assessment.
    
    AI analyzes vehicle images to detect:
    - Visible damage (dents, scratches, rust)
    - Overall condition rating
    - Specific areas of concern
    - Repair recommendations
    
    Relationships:
    - ONE vehicle
    """
    
    __tablename__ = "vehicle_condition_reports"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Key to Vehicle
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Detection Results
    damage_detected = Column(String, default=False, nullable=False)
    condition_score = Column(Integer, nullable=True)  # 0-100 score
    damage_details = Column(Text, nullable=True)  # JSON string of damage areas
    recommendations = Column(Text, nullable=True)
    
    # Timestamp
    processed_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    vehicle = relationship("Vehicle", back_populates="condition_reports")
    
    def __repr__(self):
        return f"<VehicleConditionReport(id={self.id}, vehicle_id={self.vehicle_id}, score={self.condition_score})>"


class PriceRecommendation(Base):
    """
    AI-based price recommendation.
    
    AI suggests vehicle price based on:
    - Brand, model, year, kilometers
    - Condition assessment
    - Market data
    - Similar vehicles
    
    Relationships:
    - ONE vehicle
    """
    
    __tablename__ = "price_recommendations"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Key to Vehicle
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Price Recommendation
    recommended_price = Column(Numeric(precision=12, scale=2), nullable=False)
    price_range_min = Column(Numeric(precision=12, scale=2), nullable=True)
    price_range_max = Column(Numeric(precision=12, scale=2), nullable=True)
    
    # Factors (JSON string)
    factors = Column(Text, nullable=True)  # JSON: factors considered in pricing
    confidence_score = Column(Integer, nullable=True)  # 0-100
    
    # Timestamp
    generated_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    vehicle = relationship("Vehicle", back_populates="price_recommendations")
    
    def __repr__(self):
        return f"<PriceRecommendation(id={self.id}, vehicle_id={self.vehicle_id}, price={self.recommended_price})>"


# Interview Explanation:
# ---------------------
# 
# AI Integration Approach:
# 
# 1. Why store AI results in database?
#    - Don't re-run expensive AI processing
#    - Show results to admin for review
#    - Audit trail: Know what AI suggested
#    - Compare AI vs actual selling price
#    - Improve AI models over time
# 
# 2. Condition Assessment Example:
#    Input: Vehicle images
#    AI Processing: Image analysis
#    Output (stored in database):
#    {
#        "damage_detected": true,
#        "condition_score": 72,
#        "damage_details": {
#            "front_bumper": "Minor scratches",
#            "left_door": "Small dent",
#            "rust_spots": ["wheel_well", "door_edge"]
#        },
#        "recommendations": "Minor cosmetic repairs needed"
#    }
# 
# 3. Price Recommendation Example:
#    Input: Brand, model, year, km, condition
#    AI Processing: Market analysis
#    Output:
#    {
#        "recommended_price": 850000,
#        "price_range_min": 800000,
#        "price_range_max": 900000,
#        "factors": {
#            "market_average": 875000,
#            "condition_adjustment": -25000,
#            "age_adjustment": -50000,
#            "mileage_adjustment": -20000
#        },
#        "confidence_score": 85
#    }
# 
# 4. Mock vs Real Implementation:
#    Development: Use mock AI service
#    - Returns dummy data
#    - Fast for testing
#    - No external dependencies
#    
#    Production: Use real AI service
#    - Actual image analysis
#    - Market data integration
#    - Accurate recommendations
# 
# 5. Confidence Score:
#    How confident AI is in result (0-100)
#    - High confidence (>80): Trust AI
#    - Medium confidence (50-80): Review needed
#    - Low confidence (<50): Manual review required
#    
#    Admin can:
#    - Accept high confidence results automatically
#    - Review medium/low confidence manually
# 
# 6. Why separate from Vehicle table?
#    - Vehicle table: Core vehicle data
#    - AI tables: Analysis results
#    - Vehicle created → AI runs later
#    - One vehicle → Multiple AI assessments over time
#    - Can re-run AI with improved models
