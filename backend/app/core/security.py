"""Security utilities: password hashing, JWT tokens, file validation, and path safety."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import uuid
from typing import Optional

import bcrypt
from fastapi import HTTPException, status
from jose import JWTError, jwt

from app.core.config import get_settings

ALGORITHM = "HS256"
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov"}
SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against its bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def create_access_token(subject: str, role: str = "reviewer", expires_minutes: Optional[int] = None) -> str:
    """Generate a signed JWT access token."""
    settings = get_settings()
    expire_delta = timedelta(minutes=expires_minutes or settings.access_token_expire_minutes)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + expire_delta).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc


def sanitize_filename(original_name: str) -> str:
    """Sanitize a filename and prefix with UUID to prevent collisions and traversal."""
    base = Path(original_name).name
    ext = Path(base).suffix.lower()
    stem = SAFE_NAME_RE.sub("_", Path(base).stem).strip("._") or "upload"
    stem = stem[:48]
    return f"{uuid.uuid4().hex[:12]}_{stem}{ext}"


def safe_resolve_within(base_dir: Path, relative_or_name: str) -> Path:
    """Resolve a path and enforce that it resides strictly inside base_dir."""
    base = base_dir.resolve()
    target = (base / relative_or_name).resolve()
    if base != target and base not in target.parents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid path: traversal outside storage directory is forbidden.",
        )
    return target


def validate_video_signature(filename: str, header_bytes: bytes) -> str:
    """Validate allowed video extension and magic bytes for MP4, AVI, and MOV."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported video extension '{ext}'. Allowed: .mp4, .avi, .mov.",
        )

    if len(header_bytes) < 12:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File is too small or unreadable to be a valid video.",
        )

    if ext in {".mp4", ".mov"}:
        # ISO Base Media File Format: bytes 4..8 are 'ftyp' (or 'moov'/'mdat'/'wide'/'free' in some MOV files)
        box_type = header_bytes[4:8]
        if box_type not in {b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File signature does not match a valid {ext.upper()} container.",
            )
    elif ext == ".avi":
        if not (header_bytes[:4] == b"RIFF" and header_bytes[8:12] == b"AVI "):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File signature does not match a valid AVI container.",
            )
    return ext
