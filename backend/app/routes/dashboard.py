from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.db import SessionLocal
from app.models import ChatSession, ChatMessage, User
from app.services.auth_service import verify_token
import time
import os
import sys

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get("/status")
async def get_system_status(db: Session = Depends(get_db)):
    """Check connectivity to DB and system info."""
    db_status = "offline"
    db_latency = 0
    
    start_time = time.time()
    try:
        db.execute(text("SELECT 1"))
        db_status = "online"
        db_latency = (time.time() - start_time) * 1000 # ms
    except Exception as e:
        print(f"DB Status Check Error: {e}")
        db_status = "error"

    return {
        "backend": "online",
        "database": db_status,
        "db_latency_ms": round(db_latency, 2),
        "os": sys.platform,
        "python_version": sys.version.split(' ')[0],
        "server_time": time.ctime()
    }

@router.get("/stats")
async def get_stats(username: str = Depends(verify_token), db: Session = Depends(get_db)):
    """Fetch high-level statistics for the dashboard."""
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Business Metrics
    total_sessions = db.query(ChatSession).filter(ChatSession.user_id == user.id).count()
    total_messages = db.query(ChatMessage).join(ChatSession).filter(ChatSession.user_id == user.id).count()
    
    # Category Distribution
    from sqlalchemy import func
    category_counts = db.query(ChatSession.category, func.count(ChatSession.id))\
        .filter(ChatSession.user_id == user.id)\
        .group_by(ChatSession.category).all()
    
    categories = {cat or "Uncategorized": count for cat, count in category_counts}

    # Latest Activity
    latest_session = db.query(ChatSession).filter(ChatSession.user_id == user.id)\
        .order_by(ChatSession.created_at.desc()).first()
    
    # Simple count of exports
    export_dir = "exports"
    export_count = 0
    if os.path.exists(export_dir):
        export_count = len([f for f in os.listdir(export_dir) if f.endswith(".xlsx")])

    return {
        "total_sessions": total_sessions,
        "total_messages": total_messages,
        "exports_available": export_count,
        "tenant_name": user.tenant.name if user.tenant else "L&T Operations",
        "categories": categories,
        "latest_activity": latest_session.title if latest_session else "No recent activity",
        "user_role": "Manager" if user.username == "admin" else "Operations Staff"
    }
