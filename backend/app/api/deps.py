"""Shared FastAPI dependencies for auth and database access."""

from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.entities import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_reviewer(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> dict:
    """
    Validate Bearer token in protected mode, or return explicit local-only demo reviewer
    when LOCAL_DEMO_MODE=true and no token is supplied.
    """
    settings = get_settings()
    if credentials and credentials.credentials:
        payload = decode_access_token(credentials.credentials)
        username = payload.get("sub")
        user = db.query(User).filter(User.username == username).first()
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive or missing.")
        return {"username": user.username, "full_name": user.full_name, "role": user.role, "demo_mode": False}

    if settings.local_demo_mode:
        return {
            "username": "local_reviewer",
            "full_name": "Local Safety Reviewer (Demo Mode)",
            "role": "reviewer",
            "demo_mode": True,
        }

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required when LOCAL_DEMO_MODE is disabled.",
    )
