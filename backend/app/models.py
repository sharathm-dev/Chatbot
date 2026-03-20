from sqlalchemy import Column, Integer, String, Text, ForeignKey, Boolean, DateTime, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy.ext.declarative import declarative_base
import uuid

Base = declarative_base()

class Tenant(Base):
    __tablename__ = "tenants"
    __table_args__ = {"schema": "Chat"}

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    company_code = Column(String(20), unique=True, nullable=False, index=True) # e.g., 'LNT', 'COMP_A'
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    users = relationship("User", back_populates="tenant")

class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "Chat"}

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("Chat.tenants.id")) # Link to Company
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(Text, nullable=False)
    full_name = Column(String(100))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    tenant = relationship("Tenant", back_populates="users")
    sessions = relationship("ChatSession", back_populates="user")

class ChatSession(Base):
    __tablename__ = "chat_sessions"
    __table_args__ = {"schema": "Chat"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(Integer, ForeignKey("Chat.users.id", ondelete="CASCADE"))
    tenant_id = Column(Integer, ForeignKey("Chat.tenants.id")) # Redundant but safe for DB-level policies
    title = Column(String(255), nullable=False)
    category = Column(String(50))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("User", back_populates="sessions")
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan")

class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("sender IN ('user', 'ai')", name="sender_check"),
        {"schema": "Chat"}
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), ForeignKey("Chat.chat_sessions.id", ondelete="CASCADE"))
    sender = Column(String(10), nullable=False)
    message_text = Column(Text, nullable=False)
    payload = Column(JSONB, default={})
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    session = relationship("ChatSession", back_populates="messages")
