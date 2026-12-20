"""Background video analysis worker: OpenCV decode -> YOLO -> ByteTrack -> Calibration -> Near-Miss."""

from datetime import datetime, timezone
from pathlib import Path
import time
from typing import Any, Optional

import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.entities import (
    AnalysisJob,
    CameraCalibration,
    ConflictZone,
    NearMissEvent,
    ObjectTrack,
    TrackObservation,
    VideoUpload,
)
from app.schemas import RiskThresholdsConfig
from app.services.calibration.homography import estimate_ground_velocity, pixel_to_ground
from app.services.conflicts.near_miss import (
    DeduplicatedConflict,
    FrameConflictSample,
    classify_interaction_pair,
    compute_zone_pet,
    deduplicate_conflict_samples,
    evaluate_track_pair_horizon,
    extract_zone_occupancies,
)
from app.services.risk.classifier import classify_conflict_risk
from app.services.vision.detector import Detection, RoadObjectDetector


CLASS_COLORS: dict[str, tuple[int, int, int]] = {
    "pedestrian": (0, 220, 255),   # Cyan/Yellow-accent in BGR
    "motorcycle": (0, 165, 255),   # Amber
    "bicycle": (180, 255, 100),    # Teal-green
    "car": (220, 180, 50),         # Electric cyan-blue
    "bus": (200, 130, 80),
    "truck": (180, 100, 220),
}


def _try_load_face_cascade() -> Optional[cv2.CascadeClassifier]:
    try:
        cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
        if cascade_path.exists():
            clf = cv2.CascadeClassifier(str(cascade_path))
            if not clf.empty():
                return clf
    except Exception:
        pass
    return None


def blur_detected_faces(frame: np.ndarray, cascade: Optional[cv2.CascadeClassifier]) -> tuple[np.ndarray, bool]:
    """Attempt best-effort face blurring on evidence exports; never claims complete anonymization."""
    if cascade is None:
        return frame, False
    out = frame.copy()
    gray = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
    faces = cascade.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=4, minSize=(18, 18))
    blurred_any = False
    for (x, y, w, h) in faces:
        roi = out[y : y + h, x : x + w]
        if roi.size > 0:
            out[y : y + h, x : x + w] = cv2.GaussianBlur(roi, (23, 23), 15)
            blurred_any = True
    return out, blurred_any


def _draw_annotations(
    frame: np.ndarray,
    active_tracks: list[Any],
    zone_polygon: Optional[list[list[float]]],
    is_calibrated: bool,
    ground_lookup: dict[int, tuple[Optional[float], Optional[float], Optional[float]]],
) -> np.ndarray:
    canvas = frame.copy()
    if zone_polygon and len(zone_polygon) >= 3:
        pts = np.asarray(zone_polygon, dtype=np.int32).reshape((-1, 1, 2))
        overlay = canvas.copy()
        cv2.fillPoly(overlay, [pts], (255, 190, 0))
        cv2.addWeighted(overlay, 0.16, canvas, 0.84, 0, canvas)
        cv2.polylines(canvas, [pts], isClosed=True, color=(255, 210, 0), thickness=2)

    for trk in active_tracks:
        x1, y1, x2, y2 = [int(round(v)) for v in trk.current_bbox]
        color = CLASS_COLORS.get(trk.class_name, (230, 230, 230))
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)

        # Draw bottom-center ground contact dot
        bcx = int(round((x1 + x2) * 0.5))
        bcy = int(round(y2))
        cv2.circle(canvas, (bcx, bcy), 4, (0, 255, 200), -1)

        # Draw recent trajectory tail
        tail = trk.history[-15:]
        if len(tail) >= 2:
            tail_pts = np.asarray([[int(p.bottom_center[0]), int(p.bottom_center[1])] for p in tail], dtype=np.int32)
            cv2.polylines(canvas, [tail_pts], False, color, 2)

        speed_str = ""
        if is_calibrated and trk.track_id in ground_lookup:
            spd = ground_lookup[trk.track_id][2]
            if spd is not None:
                speed_str = f" {spd:.1f}km/h"
        label = f"#{trk.track_id} {trk.class_name} {trk.confidence:.2f}{speed_str}"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.48, 1)
        cv2.rectangle(canvas, (x1, max(0, y1 - th - 8)), (x1 + tw + 8, y1), color, -1)
        cv2.putText(canvas, label, (x1 + 4, max(th + 2, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (15, 23, 42), 1, cv2.LINE_AA)

    mode_badge = "CALIBRATED METRIC MODE" if is_calibrated else "UNCALIBRATED IMAGE-SPACE MODE"
    cv2.putText(canvas, mode_badge, (14, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (255, 225, 120), 2, cv2.LINE_AA)
    return canvas


def run_analysis_job(job_id: str) -> None:
    """Execute full CV + ByteTrack + Near-Miss analysis job in a background thread."""
    db: Session = SessionLocal()
    settings = get_settings()
    try:
        job = db.get(AnalysisJob, job_id)
        if not job:
            return
        video = db.get(VideoUpload, job.video_id)
        if not video:
            job.status = "failed"
            job.error_message = "Associated video record not found."
            db.commit()
            return

        video_path = Path(video.file_path)
        if not video_path.exists():
            job.status = "failed"
            job.error_message = f"Video file missing at {video_path}."
            db.commit()
            return

        detector = RoadObjectDetector()
        try:
            detector.load()
        except Exception as exc:
            job.status = "failed"
            job.error_message = str(exc)
            db.commit()
            return

        calibration: Optional[CameraCalibration] = None
        homography: Optional[list[list[float]]] = None
        calib_version = "uncalibrated"
        is_calibrated = False
        if job.calibration_id:
            calibration = db.get(CameraCalibration, job.calibration_id)
            if calibration and calibration.is_valid and calibration.homography_matrix:
                homography = calibration.homography_matrix
                is_calibrated = True
                calib_version = calibration.version

        zone: Optional[ConflictZone] = None
        zone_name = "Default Full-Frame Crossing Zone"
        zone_polygon_image: Optional[list[list[float]]] = None
        zone_polygon_ground: Optional[list[list[float]]] = None
        if job.conflict_zone_id:
            zone = db.get(ConflictZone, job.conflict_zone_id)
            if zone:
                zone_name = zone.name
                zone_polygon_image = zone.polygon_image
                zone_polygon_ground = zone.polygon_ground
        if zone_polygon_image is None and video.width > 0 and video.height > 0:
            # Default central crossing polygon inside the frame if user hasn't drawn one
            w, h = float(video.width), float(video.height)
            zone_polygon_image = [
                [w * 0.15, h * 0.35],
                [w * 0.85, h * 0.35],
                [w * 0.85, h * 0.88],
                [w * 0.15, h * 0.88],
            ]

        if is_calibrated and homography and zone_polygon_image and zone_polygon_ground is None:
            mapped = []
            for px, py in zone_polygon_image:
                gp = pixel_to_ground(homography, px, py)
                if gp is not None:
                    mapped.append([gp[0], gp[1]])
            if len(mapped) >= 3:
                zone_polygon_ground = mapped

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            job.status = "failed"
            job.error_message = "OpenCV failed to open the uploaded video file."
            db.commit()
            return

        fps = float(cap.get(cv2.CAP_PROP_FPS) or video.fps or 25.0)
        if fps <= 0:
            fps = 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or video.frame_count or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or video.width or 640)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or video.height or 360)

        job.status = "running"
        job.started_at = datetime.now(timezone.utc)
        job.total_frames = total_frames
        job.is_calibrated = is_calibrated
        job.model_name = detector.model_name
        job.model_version = detector.model_version
        db.commit()

        from app.services.tracking.bytetrack import ByteTracker

        thresholds = RiskThresholdsConfig(**(job.risk_thresholds or {}))
        tracker = ByteTracker(high_thresh=max(0.45, job.confidence_threshold), low_thresh=0.15)

        annotated_dir = settings.storage_path / "annotated" / job.id
        annotated_dir.mkdir(parents=True, exist_ok=True)
        annotated_video_file = annotated_dir / "annotated.mp4"

        # Try H.264/avc1 first for browser playback; fallback to mp4v
        writer = None
        for fourcc_name in ("avc1", "H264", "mp4v"):
            fourcc = cv2.VideoWriter_fourcc(*fourcc_name)
            candidate = cv2.VideoWriter(str(annotated_video_file), fourcc, fps, (width, height))
            if candidate.isOpened():
                writer = candidate
                break
            candidate.release()

        class_counts: dict[str, int] = {}
        total_detections = 0
        # Per-track ground trajectory buffers for velocity calculation and conflict analysis
        track_ground_points: dict[int, list[tuple[float, float]]] = {}
        track_timestamps: dict[int, list[float]] = {}
        track_obs_payload: dict[int, list[dict[str, Any]]] = {}
        frame_conflict_samples: list[FrameConflictSample] = []
        relevant_pairs_seen: set[tuple[int, int]] = set()
        keyframe_paths: dict[int, Path] = {}

        t_start = time.perf_counter()
        frame_idx = 0
        face_cascade = _try_load_face_cascade()

        while True:
            # Periodically check cancellation
            if frame_idx % 10 == 0:
                db.refresh(job)
                if job.cancel_requested:
                    job.status = "cancelled"
                    job.completed_at = datetime.now(timezone.utc)
                    job.elapsed_seconds = round(time.perf_counter() - t_start, 3)
                    db.commit()
                    cap.release()
                    if writer is not None:
                        writer.release()
                    return

            ret, frame = cap.read()
            if not ret:
                break

            timestamp_sec = frame_idx / fps
            raw_dets: list[Detection] = detector.detect_frame(frame, confidence_threshold=job.confidence_threshold)
            # Count detections above user's confidence threshold
            filtered_dets = [d for d in raw_dets if d.confidence >= job.confidence_threshold]
            total_detections += len(filtered_dets)
            for d in filtered_dets:
                class_counts[d.class_name] = class_counts.get(d.class_name, 0) + 1

            active_tracks = tracker.update(raw_dets, frame_index=frame_idx, timestamp_sec=timestamp_sec)

            # Compute ground coordinates and velocity per active track on this frame
            frame_obs_by_tid: dict[int, dict[str, Any]] = {}
            ground_lookup: dict[int, tuple[Optional[float], Optional[float], Optional[float]]] = {}

            for trk in active_tracks:
                last_pt = trk.history[-1]
                bx, by = last_pt.bottom_center
                gx: Optional[float] = None
                gy: Optional[float] = None
                vx: Optional[float] = None
                vy: Optional[float] = None
                spd_kmh: Optional[float] = None

                if is_calibrated and homography is not None:
                    gp = pixel_to_ground(homography, bx, by)
                    if gp is not None:
                        gx, gy = gp
                        buf_pts = track_ground_points.setdefault(trk.track_id, [])
                        buf_ts = track_timestamps.setdefault(trk.track_id, [])
                        buf_pts.append((gx, gy))
                        buf_ts.append(timestamp_sec)
                        # Keep sliding window of last 6 samples (~0.2-0.5s) for smooth velocity
                        vx, vy, spd_kmh = estimate_ground_velocity(buf_pts[-6:], buf_ts[-6:])

                ground_lookup[trk.track_id] = (gx, gy, spd_kmh)
                obs_dict = {
                    "frame_index": frame_idx,
                    "timestamp_sec": timestamp_sec,
                    "track_id": trk.track_id,
                    "class_name": trk.class_name,
                    "bbox": last_pt.bbox,
                    "bottom_center": last_pt.bottom_center,
                    "image": last_pt.bottom_center,
                    "ground": (gx, gy) if gx is not None and gy is not None else None,
                    "velocity": (vx, vy) if vx is not None and vy is not None else None,
                    "speed_kmh": spd_kmh,
                    "confidence": last_pt.confidence,
                    "is_interpolated": False,
                }
                track_obs_payload.setdefault(trk.track_id, []).append(obs_dict)
                frame_obs_by_tid[trk.track_id] = obs_dict

            # Pairwise interaction & TTC evaluation on synchronized active tracks
            tids = sorted(frame_obs_by_tid.keys())
            trk_map = {t.track_id: t for t in active_tracks}
            for i in range(len(tids)):
                for j in range(i + 1, len(tids)):
                    ta = trk_map[tids[i]]
                    tb = trk_map[tids[j]]
                    pair_cat = classify_interaction_pair(ta.class_name, tb.class_name)
                    if pair_cat is not None:
                        relevant_pairs_seen.add((min(ta.track_id, tb.track_id), max(ta.track_id, tb.track_id)))
                    sample = evaluate_track_pair_horizon(
                        thresholds=thresholds,
                        obs_a=frame_obs_by_tid[ta.track_id],
                        obs_b=frame_obs_by_tid[tb.track_id],
                        class_a=ta.class_name,
                        class_b=tb.class_name,
                        quality_a=ta.quality_score,
                        quality_b=tb.quality_score,
                        occlusion_flag=(ta.occlusion_flag or tb.occlusion_flag),
                        is_calibrated=is_calibrated,
                    )
                    if sample is not None:
                        frame_conflict_samples.append(sample)

            annotated_frame = _draw_annotations(
                frame=frame,
                active_tracks=active_tracks,
                zone_polygon=zone_polygon_image,
                is_calibrated=is_calibrated,
                ground_lookup=ground_lookup,
            )
            if writer is not None:
                writer.write(annotated_frame)

            # Save periodic annotated preview keyframes for instant scrubber/UI display
            if frame_idx % max(1, int(round(fps / 2))) == 0 or frame_idx == 0:
                kf_path = annotated_dir / f"frame_{frame_idx:06d}.jpg"
                cv2.imwrite(str(kf_path), annotated_frame)
                keyframe_paths[frame_idx] = kf_path

            frame_idx += 1
            if frame_idx % 5 == 0 or (total_frames > 0 and frame_idx >= total_frames):
                elapsed = max(1e-3, time.perf_counter() - t_start)
                job.processed_frames = frame_idx
                job.progress_pct = round(min(92.0, (frame_idx / max(1, total_frames)) * 92.0), 1)
                job.processing_fps = round(frame_idx / elapsed, 2)
                job.elapsed_seconds = round(elapsed, 2)
                db.commit()

        cap.release()
        if writer is not None:
            writer.release()

        all_tracks = tracker.finalize()
        # Keep tracks with at least 2 observations to suppress single-frame spurious noise
        valid_tracks = [t for t in all_tracks if t.hits >= 2]

        # Persist ObjectTrack + TrackObservation rows
        track_history_for_zone: dict[int, tuple[str, list[dict]]] = {}
        for trk in valid_tracks:
            obs_list = track_obs_payload.get(trk.track_id, [])
            speeds = [o["speed_kmh"] for o in obs_list if o["speed_kmh"] is not None]
            db_track = ObjectTrack(
                analysis_id=job.id,
                tracker_track_id=trk.track_id,
                class_name=trk.class_name,
                avg_confidence=round(trk.avg_confidence, 4),
                first_frame=trk.start_frame,
                last_frame=trk.last_frame,
                frame_count=trk.hits,
                missing_frames=trk.missing_frames,
                quality_score=round(trk.quality_score, 4),
                occlusion_flag=trk.occlusion_flag,
                max_speed_kmh=round(max(speeds), 2) if speeds else None,
                speed_calibrated=bool(is_calibrated and len(speeds) > 0),
            )
            db.add(db_track)
            db.flush()

            for o in obs_list:
                gx, gy = o["ground"] if o["ground"] is not None else (None, None)
                vx, vy = o["velocity"] if o["velocity"] is not None else (None, None)
                db.add(
                    TrackObservation(
                        track_id=db_track.id,
                        frame_index=o["frame_index"],
                        timestamp_sec=round(o["timestamp_sec"], 4),
                        bbox_x1=round(o["bbox"][0], 2),
                        bbox_y1=round(o["bbox"][1], 2),
                        bbox_x2=round(o["bbox"][2], 2),
                        bbox_y2=round(o["bbox"][3], 2),
                        ground_x=round(gx, 3) if gx is not None else None,
                        ground_y=round(gy, 3) if gy is not None else None,
                        velocity_x=round(vx, 3) if vx is not None else None,
                        velocity_y=round(vy, 3) if vy is not None else None,
                        speed_kmh=round(o["speed_kmh"], 2) if o["speed_kmh"] is not None else None,
                        confidence=round(o["confidence"], 4),
                        is_interpolated=o["is_interpolated"],
                    )
                )
            track_history_for_zone[trk.track_id] = (trk.class_name, obs_list)

        # Compute zone occupancy & PET conflicts
        use_ground_zone = bool(is_calibrated and zone_polygon_ground and len(zone_polygon_ground) >= 3)
        active_poly = zone_polygon_ground if use_ground_zone else zone_polygon_image
        if active_poly and len(active_poly) >= 3:
            occupancies = extract_zone_occupancies(track_history_for_zone, active_poly, use_ground_coords=use_ground_zone)
            trk_obj_map = {t.track_id: t for t in valid_tracks}
            for i in range(len(occupancies)):
                for j in range(i + 1, len(occupancies)):
                    oa = occupancies[i]
                    ob = occupancies[j]
                    if oa.track_id == ob.track_id:
                        continue
                    cat = classify_interaction_pair(oa.class_name, ob.class_name)
                    if cat is None:
                        continue
                    relevant_pairs_seen.add((min(oa.track_id, ob.track_id), max(oa.track_id, ob.track_id)))
                    pet_res = compute_zone_pet(oa, ob, max_pet_window_sec=thresholds.pet_moderate_sec * 1.5)
                    if pet_res is None:
                        continue

                    obs_a_list = track_obs_payload.get(oa.track_id, [])
                    obs_b_list = track_obs_payload.get(ob.track_id, [])
                    pt_a = next((o for o in obs_a_list if o["frame_index"] >= pet_res.conflict_frame), obs_a_list[-1] if obs_a_list else None)
                    pt_b = next((o for o in obs_b_list if o["frame_index"] >= pet_res.conflict_frame), obs_b_list[-1] if obs_b_list else None)
                    if pt_a is None or pt_b is None:
                        continue
                    mid_x = float((pt_a["bottom_center"][0] + pt_b["bottom_center"][0]) * 0.5)
                    mid_y = float((pt_a["bottom_center"][1] + pt_b["bottom_center"][1]) * 0.5)
                    dist_px = float(np.hypot(pt_b["bottom_center"][0] - pt_a["bottom_center"][0], pt_b["bottom_center"][1] - pt_a["bottom_center"][1]))
                    dist_m = None
                    if is_calibrated and pt_a.get("ground") and pt_b.get("ground"):
                        dist_m = float(np.hypot(pt_b["ground"][0] - pt_a["ground"][0], pt_b["ground"][1] - pt_a["ground"][1]))
                    ta_obj = trk_obj_map.get(oa.track_id)
                    tb_obj = trk_obj_map.get(ob.track_id)
                    frame_conflict_samples.append(
                        FrameConflictSample(
                            frame_index=pet_res.conflict_frame,
                            timestamp_sec=pet_res.timestamp_sec,
                            track_a_id=oa.track_id,
                            track_b_id=ob.track_id,
                            class_a=oa.class_name,
                            class_b=ob.class_name,
                            interaction_category=cat,
                            ttc_sec=None,
                            pet_sec=pet_res.pet_sec,
                            overlapping_occupancy=pet_res.overlapping_occupancy,
                            distance_m=dist_m,
                            distance_px=dist_px,
                            max_speed_kmh=max(
                                [s for s in (pt_a.get("speed_kmh"), pt_b.get("speed_kmh")) if s is not None],
                                default=None,
                            ),
                            is_calibrated=is_calibrated,
                            quality_a=ta_obj.quality_score if ta_obj else 0.5,
                            quality_b=tb_obj.quality_score if tb_obj else 0.5,
                            occlusion_flag=(ta_obj.occlusion_flag if ta_obj else False) or (tb_obj.occlusion_flag if tb_obj else False),
                            center_image_x=mid_x,
                            center_image_y=mid_y,
                        )
                    )

        # Deduplicate conflict samples into events and store evidence frames
        dedup_events: list[DeduplicatedConflict] = deduplicate_conflict_samples(frame_conflict_samples, merge_gap_sec=1.5)
        evidence_dir = settings.storage_path / "evidence" / job.id
        evidence_dir.mkdir(parents=True, exist_ok=True)

        # Re-open original video once only if we need exact evidence frames
        ev_cap = cv2.VideoCapture(str(video_path)) if dedup_events else None
        trk_by_id = {t.track_id: t for t in valid_tracks}

        for idx, conflict in enumerate(dedup_events):
            assessment = classify_conflict_risk(conflict, thresholds, zone_name=zone_name)
            ev_frame_path_str: Optional[str] = None
            if ev_cap is not None and ev_cap.isOpened():
                ev_cap.set(cv2.CAP_PROP_POS_FRAMES, conflict.evidence_frame_index)
                ok, raw_ev_frame = ev_cap.read()
                if ok:
                    # Highlight involved two tracks on the evidence frame
                    involved_obs = []
                    for tid in (conflict.track_a_id, conflict.track_b_id):
                        obs_list = track_obs_payload.get(tid, [])
                        match = min(obs_list, key=lambda o: abs(o["frame_index"] - conflict.evidence_frame_index), default=None)
                        if match:
                            involved_obs.append((tid, trk_by_id.get(tid), match))

                    ev_img, _ = blur_detected_faces(raw_ev_frame, face_cascade)
                    for tid, trk_obj, m in involved_obs:
                        x1, y1, x2, y2 = [int(round(v)) for v in m["bbox"]]
                        box_color = (0, 0, 255) if assessment.risk_level == "High" else (0, 165, 255)
                        cv2.rectangle(ev_img, (x1, y1), (x2, y2), box_color, 3)
                        cls_lbl = trk_obj.class_name if trk_obj else m["class_name"]
                        cv2.putText(
                            ev_img,
                            f"#{tid} {cls_lbl}",
                            (x1, max(18, y1 - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.6,
                            box_color,
                            2,
                        )
                    banner = f"{assessment.risk_level.upper()} | t={conflict.timestamp_sec:.2f}s"
                    if conflict.ttc_min_sec is not None:
                        banner += f" | TTC={conflict.ttc_min_sec:.2f}s"
                    if conflict.pet_sec is not None:
                        banner += f" | PET={conflict.pet_sec:.2f}s"
                    elif conflict.overlapping_occupancy:
                        banner += " | OVERLAP"
                    cv2.putText(ev_img, banner, (14, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
                    ev_file = evidence_dir / f"event_{idx + 1:03d}_f{conflict.evidence_frame_index}.jpg"
                    cv2.imwrite(str(ev_file), ev_img)
                    ev_frame_path_str = str(ev_file)

            db.add(
                NearMissEvent(
                    analysis_id=job.id,
                    conflict_zone_id=zone.id if zone else None,
                    zone_name=zone_name,
                    timestamp_sec=round(conflict.timestamp_sec, 3),
                    start_sec=round(conflict.start_sec, 3),
                    end_sec=round(conflict.end_sec, 3),
                    evidence_frame_index=conflict.evidence_frame_index,
                    track_a_id=conflict.track_a_id,
                    track_b_id=conflict.track_b_id,
                    class_a=conflict.class_a,
                    class_b=conflict.class_b,
                    interaction_category=conflict.interaction_category,
                    ttc_min_sec=round(conflict.ttc_min_sec, 3) if conflict.ttc_min_sec is not None else None,
                    pet_sec=round(conflict.pet_sec, 3) if conflict.pet_sec is not None else None,
                    overlapping_occupancy=conflict.overlapping_occupancy,
                    min_distance_m=round(conflict.min_distance_m, 3) if conflict.min_distance_m is not None else None,
                    min_distance_px=round(conflict.min_distance_px, 2) if conflict.min_distance_px is not None else None,
                    max_speed_kmh=round(conflict.max_speed_kmh, 2) if conflict.max_speed_kmh is not None else None,
                    is_calibrated=conflict.is_calibrated,
                    risk_level=assessment.risk_level,
                    risk_score=assessment.risk_score,
                    explanation=assessment.explanation,
                    quality_flags=assessment.quality_flags,
                    model_name=detector.model_name,
                    model_version=detector.model_version,
                    calibration_version=calib_version,
                    risk_thresholds=thresholds.model_dump(),
                    evidence_frame_path=ev_frame_path_str,
                    center_image_x=round(conflict.center_image_x, 2),
                    center_image_y=round(conflict.center_image_y, 2),
                    review_status="unreviewed",
                )
            )

        if ev_cap is not None:
            ev_cap.release()

        total_elapsed = max(1e-3, time.perf_counter() - t_start)
        job.status = "completed"
        job.progress_pct = 100.0
        job.processed_frames = frame_idx
        job.total_frames = frame_idx
        job.processing_fps = round(frame_idx / total_elapsed, 2)
        job.elapsed_seconds = round(total_elapsed, 2)
        job.detection_counts = {"total_detections": total_detections, "unique_tracks": len(valid_tracks)}
        job.class_distribution = class_counts
        job.relevant_interactions_count = len(relevant_pairs_seen)
        job.annotated_video_path = str(annotated_video_file) if annotated_video_file.exists() else None
        job.completed_at = datetime.now(timezone.utc)
        db.commit()

    except Exception as exc:
        db.rollback()
        job = db.get(AnalysisJob, job_id)
        if job:
            job.status = "failed"
            job.error_message = f"Analysis failed: {exc}"
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()
