"""Video upload, calibration, and conflict-zone configuration routes."""

from pathlib import Path
from typing import Optional

import cv2
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_reviewer
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import safe_resolve_within, sanitize_filename, validate_video_signature
from app.models.entities import Camera, CameraCalibration, ConflictZone, RoadSite, VideoUpload
from app.schemas import (
    CalibrationCreate,
    CalibrationOut,
    ConflictZoneCreate,
    ConflictZoneOut,
    VideoOut,
)
from app.services.calibration.homography import compute_homography_calibration, pixel_to_ground

router = APIRouter(tags=["Road Vision & Calibration"])


@router.post("/api/videos/upload", response_model=VideoOut, status_code=status.HTTP_201_CREATED)
async def upload_video(
    file: UploadFile = File(...),
    camera_identifier: str = Form(default="CAM-01"),
    site_label: Optional[str] = Form(default=None),
    site_id: Optional[str] = Form(default=None),
    source_type: str = Form(default="recorded_video"),
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_reviewer),
) -> VideoUpload:
    if source_type not in {"recorded_video", "synthetic_test"}:
        raise HTTPException(status_code=400, detail="source_type must be 'recorded_video' or 'synthetic_test'.")

    settings = get_settings()
    max_bytes = settings.upload_max_mb * 1024 * 1024
    orig_name = file.filename or "upload.mp4"

    # Stream upload in 1MB chunks to avoid loading large videos into RAM
    safe_name = sanitize_filename(orig_name)
    dest_path = safe_resolve_within(settings.storage_path / "videos", safe_name)

    total_bytes = 0
    header_bytes = b""
    try:
        with dest_path.open("wb") as out_f:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                if total_bytes == 0:
                    header_bytes = chunk[:32]
                    validate_video_signature(orig_name, header_bytes)
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"Video exceeds upload limit of {settings.upload_max_mb} MB.",
                    )
                out_f.write(chunk)
    except HTTPException:
        if dest_path.exists():
            dest_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        if dest_path.exists():
            dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Failed to save uploaded video: {exc}") from exc

    if total_bytes == 0:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    cap = cv2.VideoCapture(str(dest_path))
    if not cap.isOpened():
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="OpenCV could not decode the uploaded video file.")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    ok_frame, _ = cap.read()
    cap.release()

    if not ok_frame or width <= 0 or height <= 0:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Video contains no readable frames.")

    duration_sec = round(frame_count / fps, 3) if fps > 0 and frame_count > 0 else 0.0

    # Ensure camera record exists
    if site_id:
        site_obj = db.get(RoadSite, site_id)
        if not site_obj:
            site_id = None
    camera = db.query(Camera).filter(Camera.camera_identifier == camera_identifier).first()
    if not camera:
        camera = Camera(camera_identifier=camera_identifier, site_id=site_id, description=site_label)
        db.add(camera)
        db.flush()

    video = VideoUpload(
        camera_id=camera.id,
        site_id=site_id or camera.site_id,
        original_filename=Path(orig_name).name[:255],
        stored_filename=safe_name,
        file_path=str(dest_path),
        file_size_bytes=total_bytes,
        fps=round(fps, 3),
        duration_seconds=duration_sec,
        width=width,
        height=height,
        frame_count=frame_count,
        source_type=source_type,
        camera_identifier=camera_identifier,
        site_label=site_label,
    )
    db.add(video)
    db.commit()
    db.refresh(video)
    return video


@router.get("/api/videos", response_model=list[VideoOut])
def list_videos(db: Session = Depends(get_db)) -> list[VideoUpload]:
    return db.query(VideoUpload).order_by(VideoUpload.created_at.desc()).all()


@router.get("/api/videos/{video_id}/stream")
def stream_video(video_id: str, db: Session = Depends(get_db)):
    video = db.get(VideoUpload, video_id)
    if not video or not Path(video.file_path).exists():
        raise HTTPException(status_code=404, detail="Video not found.")
    return FileResponse(video.file_path, media_type="video/mp4", filename=video.original_filename)


@router.get("/api/videos/{video_id}/frame")
def get_video_frame(video_id: str, frame_index: int = 0, db: Session = Depends(get_db)):
    video = db.get(VideoUpload, video_id)
    if not video or not Path(video.file_path).exists():
        raise HTTPException(status_code=404, detail="Video not found.")

    cap = cv2.VideoCapture(video.file_path)
    if not cap.isOpened():
        raise HTTPException(status_code=500, detail="Could not open video.")
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 1)
    safe_idx = max(0, min(frame_index, max(0, total - 1)))
    cap.set(cv2.CAP_PROP_POS_FRAMES, safe_idx)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise HTTPException(status_code=500, detail="Could not read requested frame.")

    ok_enc, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    if not ok_enc:
        raise HTTPException(status_code=500, detail="Failed to encode frame.")
    return Response(content=buf.tobytes(), media_type="image/jpeg")


@router.post("/api/calibrations", response_model=CalibrationOut, status_code=status.HTTP_201_CREATED)
def create_calibration(
    payload: CalibrationCreate,
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_reviewer),
) -> CameraCalibration:
    if payload.video_id and not db.get(VideoUpload, payload.video_id):
        raise HTTPException(status_code=404, detail="Video not found.")

    res = compute_homography_calibration(payload.image_points, payload.ground_points)
    calib = CameraCalibration(
        video_id=payload.video_id,
        camera_id=payload.camera_id,
        version=payload.version,
        image_points=payload.image_points,
        ground_points=payload.ground_points,
        homography_matrix=res.homography_matrix,
        reprojection_error_px=round(res.reprojection_error_px, 3) if res.reprojection_error_px is not None else None,
        is_valid=res.is_valid,
        quality_label=res.quality_label,
        notes=payload.notes or res.notes,
    )
    db.add(calib)
    db.commit()
    db.refresh(calib)
    return calib


@router.get("/api/calibrations", response_model=list[CalibrationOut])
def list_calibrations(video_id: Optional[str] = None, db: Session = Depends(get_db)) -> list[CameraCalibration]:
    q = db.query(CameraCalibration)
    if video_id:
        q = q.filter(CameraCalibration.video_id == video_id)
    return q.order_by(CameraCalibration.created_at.desc()).all()


@router.get("/api/calibrations/{calibration_id}", response_model=CalibrationOut)
def get_calibration(calibration_id: str, db: Session = Depends(get_db)) -> CameraCalibration:
    calib = db.get(CameraCalibration, calibration_id)
    if not calib:
        raise HTTPException(status_code=404, detail="Calibration not found.")
    return calib


@router.post("/api/conflict-zones", response_model=ConflictZoneOut, status_code=status.HTTP_201_CREATED)
def create_conflict_zone(
    payload: ConflictZoneCreate,
    calibration_id: Optional[str] = None,
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_reviewer),
) -> ConflictZone:
    video = db.get(VideoUpload, payload.video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found.")

    polygon_ground = None
    if calibration_id:
        calib = db.get(CameraCalibration, calibration_id)
        if calib and calib.is_valid and calib.homography_matrix:
            mapped = []
            for px, py in payload.polygon_image:
                gp = pixel_to_ground(calib.homography_matrix, px, py)
                if gp is not None:
                    mapped.append([round(gp[0], 3), round(gp[1], 3)])
            if len(mapped) >= 3:
                polygon_ground = mapped

    zone = ConflictZone(
        video_id=payload.video_id,
        name=payload.name,
        zone_type=payload.zone_type,
        polygon_image=payload.polygon_image,
        polygon_ground=polygon_ground,
    )
    db.add(zone)
    db.commit()
    db.refresh(zone)
    return zone


@router.get("/api/conflict-zones", response_model=list[ConflictZoneOut])
def list_conflict_zones(video_id: Optional[str] = None, db: Session = Depends(get_db)) -> list[ConflictZone]:
    q = db.query(ConflictZone)
    if video_id:
        q = q.filter(ConflictZone.video_id == video_id)
    return q.order_by(ConflictZone.created_at.desc()).all()
