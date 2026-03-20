from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from app.services.ai_service import generate_ai_response
from app.services.sql_service import execute_query
from app.services.excel_service import export_to_excel
from app.services.security import validate_sql
from app.services.auth_service import verify_token
from app.utils.formatter import format_empty
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy.sql import func
from app.db import SessionLocal
from app.models import ChatSession, ChatMessage, User
from typing import List, Optional
import os
import logging
import uuid
import datetime
import pandas as pd

router = APIRouter(prefix="/api")

class ChatRequest(BaseModel):
    message: str
    sessionId: Optional[str] = None

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def clean_data_for_json(df: pd.DataFrame):
    """Replaces NaN with None and converts date/datetime objects to strings."""
    if df.empty:
        return []
    
    # Create a copy to avoid side effects
    df_clean = df.copy()
    
    # Handle NaN/Inf
    df_clean = df_clean.replace({float('nan'): None, float('inf'): None, float('-inf'): None})
    
    # Convert date and datetime columns to string
    for col in df_clean.columns:
        if pd.api.types.is_datetime64_any_dtype(df_clean[col]):
            df_clean[col] = df_clean[col].dt.strftime('%Y-%m-%d %H:%M:%S')
        else:
            # Fallback for individual objects that are dates (common with databases)
            df_clean[col] = df_clean[col].apply(
                lambda x: x.isoformat() if isinstance(x, (datetime.date, datetime.datetime)) else x
            )
            
    return df_clean.to_dict(orient="records")

@router.post("/chat/")
async def chat(request: ChatRequest, username: str = Depends(verify_token), db: Session = Depends(get_db)):
    try:
        # 1. Get User
        user = db.query(User).filter(User.username == username).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        # 2. Get or Create Session
        current_session = None
        if request.sessionId:
            try:
                session_uuid = uuid.UUID(request.sessionId)
                current_session = db.query(ChatSession).filter(ChatSession.id == session_uuid, ChatSession.user_id == user.id).first()
            except ValueError:
                pass

        if not current_session:
            # 1. Improved Title Generation
            clean_title = request.message.split('\n')[0].strip()
            title = clean_title[:45] + ("..." if len(clean_title) > 45 else "")
            
            # 2. Automatic Categorization
            category = "General Inquiry"
            msg_lower = request.message.lower()
            if "production" in msg_lower and "target" in msg_lower:
                category = "Comparison"
            elif "production" in msg_lower or "dispatch" in msg_lower:
                category = "Production"
            elif "target" in msg_lower or "capacity" in msg_lower:
                category = "Targets"
            elif "excel" in msg_lower or "report" in msg_lower:
                category = "Reporting"

            # Create session with metadata
            current_session = ChatSession(
                user_id=user.id, 
                tenant_id=user.tenant_id,
                title=title,
                category=category # Now populated!
            )
            db.add(current_session)
            db.commit()
            db.refresh(current_session)

        # 3. Save User Message
        user_msg = ChatMessage(
            session_id=current_session.id,
            sender="user",
            message_text=request.message,
            payload={}
        )
        db.add(user_msg)
        db.commit()

        # 4. Generate AI response
        ai_output = await generate_ai_response(request.message)

        sql = ai_output.get("sql")
        explanation = ai_output.get("explanation", "I cannot process that request.")
        export_flag = ai_output.get("export_excel", False)

        if not sql:
            # Save AI response text even if no SQL
            ai_msg = ChatMessage(
                session_id=current_session.id,
                sender="ai",
                message_text=explanation,
                payload={}
            )
            db.add(ai_msg)
            db.commit()
            return {"text": explanation, "sessionId": str(current_session.id)}

        # Robust SQL validation
        validate_sql(sql)

        df = execute_query(sql)

        if df.empty:
            explanation_empty = format_empty()
            ai_msg = ChatMessage(
                session_id=current_session.id,
                sender="ai",
                message_text=explanation_empty,
                payload={"sql": sql}
            )
            db.add(ai_msg)
            db.commit()
            return {"text": explanation_empty, "sessionId": str(current_session.id)}

        # 5. Handle Results and Potential Data Overload
        is_large_data = len(df) > 10
        response_data = {
            "text": explanation,
            "sessionId": str(current_session.id)
        }

        if export_flag or is_large_data:
            # Generate Excel for the full dataset
            file_name = export_to_excel(df)
            
            if is_large_data:
                # Add a notice for large data preview
                explanation += f"\n\n*(Note: Found {len(df)} records. Showing the first 10 rows as a preview. The full report is available as an Excel file.)*"
                preview_data = clean_data_for_json(df.head(10))
            else:
                # Small data but user asked for Excel
                preview_data = clean_data_for_json(df)

            response_data.update({
                "text": explanation,
                "fileUrl": f"/api/download/{file_name}",
                "wantsExcel": True,
                "data": preview_data
            })
        else:
            # Small data, no Excel needed
            response_data.update({
                "data": clean_data_for_json(df)
            })

        # Save AI Response to DB
        ai_msg = ChatMessage(
            session_id=current_session.id,
            sender="ai",
            message_text=explanation,
            payload={
                "sql": sql,
                "data": response_data.get("data"),
                "fileUrl": response_data.get("fileUrl"),
                "wantsExcel": response_data.get("wantsExcel")
            }
        )
        db.add(ai_msg)
        
        # Update session timestamp
        current_session.updated_at = func.now()
        
        db.commit()

        return response_data

    except Exception as e:
        # Prevent leaking raw exceptions to frontend in production
        logging.error(f"Chat API Error: {str(e)}")
        raise HTTPException(status_code=500, detail="We encountered an issue processing your request. Please try again.")

@router.get("/download/{filename}")
def download_file(filename: str):
    # Security: Prevent path traversal (e.g. ../../../etc/passwd)
    filename = os.path.basename(filename)
    file_path = os.path.join("exports", filename)
    
    # Only allow downloading .xlsx files to prevent arbitrary file reading
    if not filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Invalid file type")
        
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
        
    return FileResponse(
        path=file_path, 
        filename=filename, 
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
