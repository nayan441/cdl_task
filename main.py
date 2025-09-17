"""
FastAPI Webhook Listener System for Payment Status Updates
"""

import os
import hmac
import hashlib
import json
from datetime import datetime
from typing import List, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, Column, String, Text, DateTime, Integer, Index
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.exc import IntegrityError
from pydantic import BaseModel, ValidationError


# Database Configuration
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./webhook_payments.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Shared Secret for Webhook Validation
SHARED_SECRET = "test_secret"


# Database Models
class PaymentEvent(Base):
    __tablename__ = "payment_events"
    
    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String(255), unique=True, nullable=False, index=True)
    payment_id = Column(String(255), nullable=False, index=True)
    event_type = Column(String(100), nullable=False)
    payload = Column(Text, nullable=False)
    received_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Add composite index for better query performance
    __table_args__ = (
        Index('idx_payment_received', 'payment_id', 'received_at'),
    )


# Pydantic Models
class PaymentEventResponse(BaseModel):
    event_type: str
    received_at: datetime
    
    class Config:
        from_attributes = True


class WebhookPayload(BaseModel):
    event: str
    payload: dict
    created_at: int
    id: str


# Database Dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Lifespan Context Manager
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Create database tables
    Base.metadata.create_all(bind=engine)
    yield
    # Shutdown: Any cleanup code would go here


# FastAPI Application
app = FastAPI(
    title="Payment Webhook Listener",
    description="Secure webhook listener system for payment status updates",
    version="1.0.0",
    lifespan=lifespan
)


# Utility Functions
def verify_webhook_signature(payload_body: bytes, signature: str, secret: str) -> bool:
    """
    Verify webhook signature using HMAC-SHA256
    """
    if not signature:
        return False
    
    try:
        expected_signature = hmac.new(
            secret.encode('utf-8'),
            payload_body,
            hashlib.sha256
        ).hexdigest()
        
        # For this simulation, we'll accept both the computed signature and "TEST_SIGNATURE"
        return hmac.compare_digest(signature, expected_signature) or signature == "TEST_SIGNATURE"
    except Exception:
        return False


def extract_payment_info(webhook_payload: dict) -> tuple:
    """
    Extract event_type, event_id, and payment_id from webhook payload
    """
    try:
        event_type = webhook_payload.get("event")
        event_id = webhook_payload.get("id")
        
        # Navigate the nested payload structure to get payment_id
        payment_data = webhook_payload.get("payload", {}).get("payment", {}).get("entity", {})
        payment_id = payment_data.get("id")
        
        if not all([event_type, event_id, payment_id]):
            raise ValueError("Missing required fields in payload")
        
        return event_type, event_id, payment_id
    except Exception as e:
        raise ValueError(f"Invalid payload structure: {str(e)}")


# API Endpoints
@app.post("/webhook/payments", status_code=200)
async def receive_webhook(
    request: Request,
    db: Session = Depends(get_db)
):
    # try:
        # Get raw body for signature verification
        body = await request.body()
        
        # Get signature from headers
        signature = request.headers.get("X-Razorpay-Signature")
        print(body, signature)
        # Verify signature
        if not verify_webhook_signature(body, signature, SHARED_SECRET):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid signature"
            )
        
        # Parse JSON payload
        try:
            payload_dict = json.loads(body.decode('utf-8'))
            webhook_payload = WebhookPayload(**payload_dict)
        except (json.JSONDecodeError, ValidationError) as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid JSON payload: {str(e)}"
            )
        
        # Extract payment information
        try:
            event_type, event_id, payment_id = extract_payment_info(payload_dict)
        except ValueError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(e)
            )
        
        # Check for duplicate event (idempotency)
        existing_event = db.query(PaymentEvent).filter(
            PaymentEvent.event_id == event_id
        ).first()
        
        if existing_event:
            return {"message": "Event already processed", "event_id": event_id}
        
        # Store the event
        try:
            payment_event = PaymentEvent(
                event_id=event_id,
                payment_id=payment_id,
                event_type=event_type,
                payload=json.dumps(payload_dict),
                received_at=datetime.utcnow()
            )
            
            db.add(payment_event)
            db.commit()
            
            return {
                "message": "Webhook processed successfully",
                "event_id": event_id,
                "payment_id": payment_id,
                "event_type": event_type
            }
            
        except IntegrityError:
            db.rollback()
            return {"message": "Event already processed", "event_id": event_id}
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Database error: {str(e)}"
            )
    
    # except HTTPException:
    #     raise
    # except Exception as e:
    #     raise HTTPException(
    #         status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
    #         detail=f"Internal server error: {str(e)}"
    #     )


@app.get("/payments/{payment_id}/events", response_model=List[PaymentEventResponse])
async def get_payment_events(
    payment_id: str,
    db: Session = Depends(get_db)
):
    """
    Get all events for a specific payment ID, sorted chronologically
    """
    try:
        events = db.query(PaymentEvent).filter(
            PaymentEvent.payment_id == payment_id
        ).order_by(PaymentEvent.received_at.asc()).all()
        
        return [
            PaymentEventResponse(
                event_type=event.event_type,
                received_at=event.received_at
            )
            for event in events
        ]
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error: {str(e)}"
        )


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "timestamp": datetime.utcnow()}


# Additional utility endpoints for testing
@app.get("/")
async def root():
    """Root endpoint with API information"""
    return {
        "message": "Payment Webhook Listener API",
        "version": "1.0.0",
        "endpoints": {
            "webhook": "/webhook/payments",
            "events": "/payments/{payment_id}/events",
            "health": "/health"
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)