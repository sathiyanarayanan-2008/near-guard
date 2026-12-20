"""System health, dependency verification, auth, and road site endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_current_reviewer
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token, verify_password
from app.models.entities import RoadSite, User
from app.schemas import (
    DependencyStatus,
    HealthResponse,
    LoginRequest,
    RoadSiteCreate,
    RoadSiteOut,
    SystemDependenciesResponse,
    TokenResponse,
)
from app.services.simulation.sumo_runner import locate_sumo_tools
from app.services.vision.detector import RoadObjectDetector

router = APIRouter(tags=["System & Sites"])


@router.get("/api/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    settings = get_settings()
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app_name=settings.app_name,
        environment=settings.app_env,
        local_demo_mode=settings.local_demo_mode,
        database_connected=db_ok,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/api/system/dependencies", response_model=SystemDependenciesResponse)
def check_dependencies(db: Session = Depends(get_db)) -> SystemDependenciesResponse:
    try:
        import cv2

        cv_status = DependencyStatus(
            name="OpenCV",
            available=True,
            version=cv2.__version__,
            details=f"OpenCV {cv2.__version__} ready for frame decoding and homography.",
        )
        haar_ok = (cv2.data.haarcascades is not None)
        redact_status = DependencyStatus(
            name="Face/Plate Redaction",
            available=haar_ok,
            version="OpenCV Haar Cascade (faces only)",
            details=(
                "Best-effort frontal-face Gaussian blur available via OpenCV Haar cascade; "
                "license plate detection is not enabled, so complete anonymization is NOT claimed."
            ),
            setup_hint="Integrate a dedicated license-plate detector before sharing sensitive public clips.",
        )
    except Exception as exc:
        cv_status = DependencyStatus(
            name="OpenCV",
            available=False,
            details=f"OpenCV unavailable: {exc}",
            setup_hint="Install opencv-python from backend/requirements.txt.",
        )
        redact_status = DependencyStatus(
            name="Face/Plate Redaction",
            available=False,
            details="Redaction unavailable without OpenCV.",
        )

    detector_info = RoadObjectDetector().check_health()
    yolo_status = DependencyStatus(
        name="YOLOv8 Object Detector",
        available=detector_info["available"],
        version=detector_info["version"],
        details=detector_info["details"],
        setup_hint=detector_info["setup_hint"],
    )

    sumo_info = locate_sumo_tools()
    sumo_status = DependencyStatus(
        name="Eclipse SUMO",
        available=sumo_info["available"],
        version=sumo_info["version"],
        details=sumo_info["details"],
        setup_hint=sumo_info["setup_hint"],
    )
    traci_status = DependencyStatus(
        name="TraCI",
        available=sumo_info["traci_available"],
        version=sumo_info["traci_version"],
        details="TraCI Python client ready." if sumo_info["traci_available"] else "TraCI Python package unavailable.",
        setup_hint=None if sumo_info["traci_available"] else "Install traci from backend/requirements.txt.",
    )

    db_ok = False
    db_details = "Database connection failed."
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
        db_details = f"Connected ({get_settings().database_url.split(':', 1)[0]})."
    except Exception as exc:
        db_details = f"Database error: {exc}"

    return SystemDependenciesResponse(
        opencv=cv_status,
        yolo_model=yolo_status,
        sumo=sumo_status,
        traci=traci_status,
        database=DependencyStatus(name="Database", available=db_ok, details=db_details),
        face_plate_redaction=redact_status,
    )


@router.post("/api/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.query(User).filter(User.username == payload.username).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")
    token = create_access_token(subject=user.username, role=user.role)
    return TokenResponse(access_token=token, username=user.username, role=user.role)


@router.get("/api/auth/me")
def whoami(reviewer: dict = Depends(get_current_reviewer)) -> dict:
    return reviewer


@router.post("/api/sites", response_model=RoadSiteOut, status_code=status.HTTP_201_CREATED)
def create_site(
    payload: RoadSiteCreate,
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_reviewer),
) -> RoadSite:
    if (payload.latitude is None) != (payload.longitude is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide both latitude and longitude, or omit both.",
        )
    site = RoadSite(
        name=payload.name,
        city=payload.city,
        description=payload.description,
        latitude=payload.latitude,
        longitude=payload.longitude,
        coordinates_verified=bool(payload.coordinates_verified and payload.latitude is not None),
    )
    db.add(site)
    db.commit()
    db.refresh(site)
    return site


@router.get("/api/sites", response_model=list[RoadSiteOut])
def list_sites(db: Session = Depends(get_db)) -> list[RoadSite]:
    return db.query(RoadSite).order_by(RoadSite.created_at.desc()).all()
