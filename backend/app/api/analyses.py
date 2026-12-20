"""Analysis job orchestration, tracks, events, review workflow, and evidence routes."""

from datetime import datetime, timezone
from pathlib import Path
import shutil
from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_reviewer
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import safe_resolve_within
from app.models.entities import (
    AnalysisJob,
    CameraCalibration,
    ConflictZone,
    NearMissEvent,
    ObjectTrack,
    ReviewRecord,
    VideoUpload,
)
from app.schemas import (
    AnalysisCreate,
    AnalysisOut,
    AnalysisProgressOut,
    EventReviewRequest,
    NearMissEventOut,
    ObjectTrackOut,
    RiskThresholdsConfig,
)
from app.services.conflicts.near_miss import DeduplicatedConflict
from app.services.risk.classifier import run_threshold_sensitivity_analysis
from app.services.vision.detector import RoadObjectDetector
from app.workers.analysis_worker import run_analysis_job

router = APIRouter(tags=["Analysis & Events"])


@router.post("/api/analyses", response_model=AnalysisOut, status_code=status.HTTP_202_ACCEPTED)
def start_analysis(
    payload: AnalysisCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_reviewer),
) -> AnalysisJob:
    video = db.get(VideoUpload, payload.video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found.")

    # Fail early with honest setup message if YOLO weights are missing
    detector_health = RoadObjectDetector().check_health()
    if not detector_health["available"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Model initialization check failed: {detector_health['details']} {detector_health.get('setup_hint') or ''}".strip(),
        )

    is_calibrated = False
    if payload.calibration_id:
        calib = db.get(CameraCalibration, payload.calibration_id)
        if not calib:
            raise HTTPException(status_code=404, detail="Calibration not found.")
        is_calibrated = bool(calib.is_valid)

    if payload.conflict_zone_id and not db.get(ConflictZone, payload.conflict_zone_id):
        raise HTTPException(status_code=404, detail="Conflict zone not found.")

    job = AnalysisJob(
        video_id=video.id,
        calibration_id=payload.calibration_id,
        conflict_zone_id=payload.conflict_zone_id,
        status="queued",
        progress_pct=0.0,
        processed_frames=0,
        total_frames=video.frame_count,
        confidence_threshold=payload.confidence_threshold,
        risk_thresholds=payload.risk_thresholds.model_dump(),
        is_calibrated=is_calibrated,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(run_analysis_job, job.id)
    return job


@router.get("/api/analyses", response_model=list[AnalysisOut])
def list_analyses(video_id: Optional[str] = None, db: Session = Depends(get_db)) -> list[AnalysisJob]:
    q = db.query(AnalysisJob)
    if video_id:
        q = q.filter(AnalysisJob.video_id == video_id)
    return q.order_by(AnalysisJob.created_at.desc()).all()


@router.get("/api/analyses/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: str, db: Session = Depends(get_db)) -> AnalysisJob:
    job = db.get(AnalysisJob, analysis_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analysis job not found.")
    return job


@router.get("/api/analyses/{analysis_id}/progress", response_model=AnalysisProgressOut)
def get_analysis_progress(analysis_id: str, db: Session = Depends(get_db)) -> AnalysisProgressOut:
    job = db.get(AnalysisJob, analysis_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analysis job not found.")
    return AnalysisProgressOut(
        id=job.id,
        status=job.status,
        progress_pct=job.progress_pct,
        processed_frames=job.processed_frames,
        total_frames=job.total_frames,
        processing_fps=job.processing_fps,
        elapsed_seconds=job.elapsed_seconds,
        error_message=job.error_message,
    )


@router.post("/api/analyses/{analysis_id}/cancel", response_model=AnalysisOut)
def cancel_analysis(
    analysis_id: str,
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_reviewer),
) -> AnalysisJob:
    job = db.get(AnalysisJob, analysis_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analysis job not found.")
    if job.status in {"completed", "failed", "cancelled"}:
        return job
    job.cancel_requested = True
    if job.status == "queued":
        job.status = "cancelled"
        job.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(job)
    return job


@router.get("/api/analyses/{analysis_id}/tracks", response_model=list[ObjectTrackOut])
def get_analysis_tracks(
    analysis_id: str,
    include_observations: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> list[ObjectTrack]:
    job = db.get(AnalysisJob, analysis_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analysis job not found.")
    q = db.query(ObjectTrack).filter(ObjectTrack.analysis_id == analysis_id)
    if include_observations:
        q = q.options(selectinload(ObjectTrack.observations))
    tracks = q.order_by(ObjectTrack.tracker_track_id.asc()).all()
    if not include_observations:
        for t in tracks:
            t.observations = []
    return tracks


@router.get("/api/analyses/{analysis_id}/events", response_model=list[NearMissEventOut])
def get_analysis_events(analysis_id: str, db: Session = Depends(get_db)) -> list[NearMissEvent]:
    job = db.get(AnalysisJob, analysis_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analysis job not found.")
    return (
        db.query(NearMissEvent)
        .filter(NearMissEvent.analysis_id == analysis_id)
        .order_by(NearMissEvent.timestamp_sec.asc())
        .all()
    )


@router.get("/api/analyses/{analysis_id}/sensitivity")
def get_sensitivity_analysis(analysis_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.get(AnalysisJob, analysis_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analysis job not found.")
    events = db.query(NearMissEvent).filter(NearMissEvent.analysis_id == analysis_id).all()
    conflicts = [
        DeduplicatedConflict(
            track_a_id=e.track_a_id,
            track_b_id=e.track_b_id,
            class_a=e.class_a,
            class_b=e.class_b,
            interaction_category=e.interaction_category,
            start_sec=e.start_sec,
            end_sec=e.end_sec,
            timestamp_sec=e.timestamp_sec,
            evidence_frame_index=e.evidence_frame_index,
            ttc_min_sec=e.ttc_min_sec,
            pet_sec=e.pet_sec,
            overlapping_occupancy=e.overlapping_occupancy,
            min_distance_m=e.min_distance_m,
            min_distance_px=e.min_distance_px,
            max_speed_kmh=e.max_speed_kmh,
            is_calibrated=e.is_calibrated,
            min_track_quality=float(e.quality_flags.get("min_track_quality", 0.5)),
            occlusion_flag=bool(e.quality_flags.get("occlusion_detected", False)),
            center_image_x=e.center_image_x or 0.0,
            center_image_y=e.center_image_y or 0.0,
        )
        for e in events
    ]
    thresholds = RiskThresholdsConfig(**(job.risk_thresholds or {}))
    return {
        "analysis_id": analysis_id,
        "event_count": len(conflicts),
        "variants": run_threshold_sensitivity_analysis(conflicts, thresholds),
        "disclaimer": "Threshold sensitivity is evaluated on detected candidate conflicts using research-assumption parameters.",
    }


@router.get("/api/analyses/{analysis_id}/annotated-video")
def download_annotated_video(analysis_id: str, db: Session = Depends(get_db)):
    job = db.get(AnalysisJob, analysis_id)
    if not job or not job.annotated_video_path:
        raise HTTPException(status_code=404, detail="Annotated video not available.")
    path = Path(job.annotated_video_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Annotated video file missing on disk.")
    return FileResponse(str(path), media_type="video/mp4", filename=f"annotated_{analysis_id}.mp4")


@router.get("/api/analyses/{analysis_id}/keyframes")
def list_annotated_keyframes(analysis_id: str) -> dict[str, Any]:
    settings = get_settings()
    kf_dir = safe_resolve_within(settings.storage_path / "annotated", analysis_id)
    if not kf_dir.exists():
        return {"analysis_id": analysis_id, "keyframes": []}
    files = sorted(kf_dir.glob("frame_*.jpg"))
    return {
        "analysis_id": analysis_id,
        "keyframes": [f.name for f in files],
    }


@router.get("/api/analyses/{analysis_id}/keyframes/{filename}")
def get_annotated_keyframe(analysis_id: str, filename: str):
    settings = get_settings()
    kf_dir = safe_resolve_within(settings.storage_path / "annotated", analysis_id)
    target = safe_resolve_within(kf_dir, filename)
    if not target.exists():
        raise HTTPException(status_code=404, detail="Keyframe image not found.")
    return FileResponse(str(target), media_type="image/jpeg")


@router.delete("/api/analyses/{analysis_id}")
def delete_analysis(
    analysis_id: str,
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_reviewer),
) -> dict[str, str]:
    job = db.get(AnalysisJob, analysis_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analysis job not found.")

    settings = get_settings()
    ann_dir = safe_resolve_within(settings.storage_path / "annotated", analysis_id)
    ev_dir = safe_resolve_within(settings.storage_path / "evidence", analysis_id)

    db.delete(job)
    db.commit()

    if ann_dir.exists():
        shutil.rmtree(ann_dir, ignore_errors=True)
    if ev_dir.exists():
        shutil.rmtree(ev_dir, ignore_errors=True)

    return {"status": "deleted", "analysis_id": analysis_id}


@router.get("/api/events", response_model=list[NearMissEventOut])
def list_events(
    review_status: Optional[str] = None,
    risk_level: Optional[str] = None,
    analysis_id: Optional[str] = None,
    db: Session = Depends(get_db),
) -> list[NearMissEvent]:
    q = db.query(NearMissEvent)
    if review_status:
        q = q.filter(NearMissEvent.review_status == review_status)
    if risk_level:
        q = q.filter(NearMissEvent.risk_level == risk_level)
    if analysis_id:
        q = q.filter(NearMissEvent.analysis_id == analysis_id)
    return q.order_by(NearMissEvent.created_at.desc()).all()


@router.get("/api/events/{event_id}", response_model=NearMissEventOut)
def get_event(event_id: str, db: Session = Depends(get_db)) -> NearMissEvent:
    ev = db.get(NearMissEvent, event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found.")
    return ev


@router.get("/api/events/{event_id}/evidence-frame")
def get_event_evidence_frame(event_id: str, db: Session = Depends(get_db)):
    ev = db.get(NearMissEvent, event_id)
    if not ev or not ev.evidence_frame_path:
        raise HTTPException(status_code=404, detail="Evidence frame not available.")
    path = Path(ev.evidence_frame_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Evidence frame file missing on disk.")
    return FileResponse(str(path), media_type="image/jpeg")


@router.patch("/api/events/{event_id}/review", response_model=NearMissEventOut)
def review_event(
    event_id: str,
    payload: EventReviewRequest,
    db: Session = Depends(get_db),
    reviewer: dict = Depends(get_current_reviewer),
) -> NearMissEvent:
    ev = db.get(NearMissEvent, event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found.")

    prev_status = ev.review_status
    reviewer_name = payload.reviewer_name or reviewer.get("full_name") or reviewer.get("username") or "reviewer"

    ev.review_status = payload.review_status
    if payload.corrected_risk_level is not None:
        ev.corrected_risk_level = payload.corrected_risk_level
    if payload.reviewer_notes is not None:
        ev.reviewer_notes = payload.reviewer_notes
    ev.reviewed_by = reviewer_name
    ev.reviewed_at = datetime.now(timezone.utc)

    db.add(
        ReviewRecord(
            event_id=ev.id,
            reviewer_name=reviewer_name,
            previous_status=prev_status,
            new_status=payload.review_status,
            corrected_risk_level=payload.corrected_risk_level,
            notes=payload.reviewer_notes,
        )
    )
    db.commit()
    db.refresh(ev)
    return ev
