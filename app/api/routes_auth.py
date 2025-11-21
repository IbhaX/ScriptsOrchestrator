from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from app.db.session import get_db
from app.db.models.user import User
from app.schemas.auth import LoginRequest, LoginResponse, UserCreate, UserRead
from app.auth.jwt import create_access_token
from app.auth.deps import get_current_user
from app.auth.rbac import Role, require_role
from app.services.security_audit import SecurityAuditService
from datetime import timedelta
from app.config import settings
import logging

logger = logging.getLogger(__name__)

router = APIRouter()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    # Get client IP for security logging
    client_ip = request.client.host
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        client_ip = forwarded_for.split(",")[0].strip()
    
    user_agent = request.headers.get("User-Agent", "")
    
    # Initialize security audit service
    security_service = SecurityAuditService(db)
    
    # Check for brute force attempts
    if security_service.check_brute_force(client_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please try again later."
        )
    
    # Detect suspicious input in login credentials
    security_service.detect_suspicious_input(
        payload.email, 
        "login_email", 
        ip_address=client_ip
    )
    security_service.detect_suspicious_input(
        payload.password, 
        "login_password", 
        ip_address=client_ip
    )
    
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        # Log failed login attempt
        security_service.log_security_event(
            event_type="login_failed",
            severity="medium",
            ip_address=client_ip,
            user_agent=user_agent,
            details={"email": payload.email}
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    
    if not user.is_active:
        security_service.log_security_event(
            event_type="login_blocked",
            severity="high",
            user_id=str(user.id),
            ip_address=client_ip,
            user_agent=user_agent,
            details={"reason": "user_inactive"}
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive")
    
    # Check for unusual access patterns
    security_service.check_unusual_access_patterns(
        str(user.id), 
        client_ip, 
        user_agent
    )
    
    access_token = create_access_token(data={"sub": str(user.id), "role": user.role})
    
    # Log successful login
    security_service.log_security_event(
        event_type="login_success",
        severity="info",
        user_id=str(user.id),
        ip_address=client_ip,
        user_agent=user_agent,
        details={"email": payload.email}
    )
    
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/register", response_model=UserRead)
def register(payload: UserCreate, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    hashed = get_password_hash(payload.password)
    user = User(
        email=payload.email,
        password_hash=hashed,
        full_name=payload.full_name,
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/users", response_model=UserRead)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(Role.admin)),
):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    hashed = get_password_hash(payload.password)
    user = User(
        email=payload.email,
        password_hash=hashed,
        full_name=payload.full_name,
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
