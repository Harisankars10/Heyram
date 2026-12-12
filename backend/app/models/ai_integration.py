"""
AI Integration Models

AI service results: vehicle condition assessment and price recommendations.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Numeric, Text, Boolean, Float
from sqlalchemy.orm import relationship

from app.core.database import Base


class VehicleConditionReport(Base):
    """
    AI-generated vehicle condition assessment.
    
    AI analyzes images to detect damage, rate condition, and recommend repairs.
    """
    
    __tablename__ = "vehicle_condition_reports"
    
    id = Column(Integer, primary_key=True, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Detection Results
    damage_detected = Column(Boolean, default=False, nullable=False)
    condition_score = Column(Float, nullable=True)
    damage_details = Column(Text, nullable=True)
    recommendations = Column(Text, nullable=True)
    
    processed_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    vehicle = relationship("Vehicle", back_populates="condition_reports")
    
    def __repr__(self):
        return f"<VehicleConditionReport(id={self.id}, vehicle_id={self.vehicle_id}, score={self.condition_score})>"


class PriceRecommendation(Base):
    """
    AI-based price recommendation.
    
    Suggests price based on brand, model, year, kilometers, condition, and market data.
    """
    
    __tablename__ = "price_recommendations"
    
    id = Column(Integer, primary_key=True, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Price Recommendation
    recommended_price = Column(Numeric(precision=12, scale=2), nullable=False)
    price_range_min = Column(Numeric(precision=12, scale=2), nullable=True)
    price_range_max = Column(Numeric(precision=12, scale=2), nullable=True)
    
    # Factors (JSON as text)
    factors = Column(Text, nullable=True)
    confidence_score = Column(Float, nullable=True)
    
    generated_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    vehicle = relationship("Vehicle", back_populates="price_recommendations")
    
    def __repr__(self):
        return f"<PriceRecommendation(id={self.id}, vehicle_id={self.vehicle_id}, price={self.recommended_price})>"
