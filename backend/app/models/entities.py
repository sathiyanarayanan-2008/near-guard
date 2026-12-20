"""SQLAlchemy ORM entities for NearGuard AI."""

from datetime import datetime, timezone
import uuid
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="reviewer")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RoadSite(Base):
    __tablename__ = "road_sites"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    city: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    coordinates_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    cameras: Mapped[list["Camera"]] = relationship(back_populates="site", cascade="all, delete-orphan")


class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    site_id: Mapped[Optional[str]] = mapped_column(ForeignKey("road_sites.id", ondelete="SET NULL"), nullable=True)
    camera_identifier: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_fixed_mount: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    site: Mapped[Optional["RoadSite"]] = relationship(back_populates="cameras")
    videos: Mapped[list["VideoUpload"]] = relationship(back_populates="camera")


class VideoUpload(Base):
    __tablename__ = "video_uploads"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    camera_id: Mapped[Optional[str]] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    site_id: Mapped[Optional[str]] = mapped_column(ForeignKey("road_sites.id", ondelete="SET NULL"), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    fps: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    width: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    height: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    frame_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="recorded_video")
    camera_identifier: Mapped[str] = mapped_column(String(64), nullable=False, default="CAM-01")
    site_label: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    camera: Mapped[Optional["Camera"]] = relationship(back_populates="videos")
    calibrations: Mapped[list["CameraCalibration"]] = relationship(back_populates="video", cascade="all, delete-orphan")
    analyses: Mapped[list["AnalysisJob"]] = relationship(back_populates="video", cascade="all, delete-orphan")


class CameraCalibration(Base):
    __tablename__ = "camera_calibrations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    video_id: Mapped[Optional[str]] = mapped_column(ForeignKey("video_uploads.id", ondelete="CASCADE"), nullable=True)
    camera_id: Mapped[Optional[str]] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    image_points: Mapped[list[list[float]]] = mapped_column(JSON, nullable=False)
    ground_points: Mapped[list[list[float]]] = mapped_column(JSON, nullable=False)
    homography_matrix: Mapped[Optional[list[list[float]]]] = mapped_column(JSON, nullable=True)
    reprojection_error_px: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    quality_label: Mapped[str] = mapped_column(String(64), nullable=False, default="unvalidated")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    video: Mapped[Optional["VideoUpload"]] = relationship(back_populates="calibrations")


class ConflictZone(Base):
    __tablename__ = "conflict_zones"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    video_id: Mapped[Optional[str]] = mapped_column(ForeignKey("video_uploads.id", ondelete="CASCADE"), nullable=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    zone_type: Mapped[str] = mapped_column(String(64), nullable=False, default="pedestrian_crossing")
    polygon_image: Mapped[list[list[float]]] = mapped_column(JSON, nullable=False)
    polygon_ground: Mapped[Optional[list[list[float]]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AnalysisJob(Base):
    __tablename__ = "analysis_jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    video_id: Mapped[str] = mapped_column(ForeignKey("video_uploads.id", ondelete="CASCADE"), nullable=False, index=True)
    calibration_id: Mapped[Optional[str]] = mapped_column(ForeignKey("camera_calibrations.id", ondelete="SET NULL"), nullable=True)
    conflict_zone_id: Mapped[Optional[str]] = mapped_column(ForeignKey("conflict_zones.id", ondelete="SET NULL"), nullable=True)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    progress_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    processed_frames: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_frames: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processing_fps: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    elapsed_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    model_name: Mapped[str] = mapped_column(String(64), nullable=False, default="yolov8n")
    model_version: Mapped[str] = mapped_column(String(64), nullable=False, default="ultralytics-8.3.50")
    confidence_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.35)
    risk_thresholds: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    is_calibrated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    detection_counts: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    class_distribution: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    relevant_interactions_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    annotated_video_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    video: Mapped["VideoUpload"] = relationship(back_populates="analyses")
    tracks: Mapped[list["ObjectTrack"]] = relationship(back_populates="analysis", cascade="all, delete-orphan")
    events: Mapped[list["NearMissEvent"]] = relationship(back_populates="analysis", cascade="all, delete-orphan")


class ObjectTrack(Base):
    __tablename__ = "object_tracks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    analysis_id: Mapped[str] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    tracker_track_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    class_name: Mapped[str] = mapped_column(String(32), nullable=False)
    avg_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    first_frame: Mapped[int] = mapped_column(Integer, nullable=False)
    last_frame: Mapped[int] = mapped_column(Integer, nullable=False)
    frame_count: Mapped[int] = mapped_column(Integer, nullable=False)
    missing_frames: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    occlusion_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    max_speed_kmh: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    speed_calibrated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    analysis: Mapped["AnalysisJob"] = relationship(back_populates="tracks")
    observations: Mapped[list["TrackObservation"]] = relationship(back_populates="track", cascade="all, delete-orphan")


class TrackObservation(Base):
    __tablename__ = "track_observations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    track_id: Mapped[str] = mapped_column(ForeignKey("object_tracks.id", ondelete="CASCADE"), nullable=False, index=True)
    frame_index: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    timestamp_sec: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_x1: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_y1: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_x2: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_y2: Mapped[float] = mapped_column(Float, nullable=False)
    ground_x: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ground_y: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    velocity_x: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    velocity_y: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    speed_kmh: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    is_interpolated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    track: Mapped["ObjectTrack"] = relationship(back_populates="observations")


class NearMissEvent(Base):
    __tablename__ = "near_miss_events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    analysis_id: Mapped[str] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    conflict_zone_id: Mapped[Optional[str]] = mapped_column(ForeignKey("conflict_zones.id", ondelete="SET NULL"), nullable=True)
    zone_name: Mapped[str] = mapped_column(String(128), nullable=False, default="Primary Intersection Zone")

    timestamp_sec: Mapped[float] = mapped_column(Float, nullable=False)
    start_sec: Mapped[float] = mapped_column(Float, nullable=False)
    end_sec: Mapped[float] = mapped_column(Float, nullable=False)
    evidence_frame_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    track_a_id: Mapped[int] = mapped_column(Integer, nullable=False)
    track_b_id: Mapped[int] = mapped_column(Integer, nullable=False)
    class_a: Mapped[str] = mapped_column(String(32), nullable=False)
    class_b: Mapped[str] = mapped_column(String(32), nullable=False)
    interaction_category: Mapped[str] = mapped_column(String(64), nullable=False)

    ttc_min_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pet_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    overlapping_occupancy: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    min_distance_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    min_distance_px: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    max_speed_kmh: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_calibrated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    risk_level: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    quality_flags: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    calibration_version: Mapped[str] = mapped_column(String(64), nullable=False, default="uncalibrated")
    risk_thresholds: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    evidence_frame_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    evidence_clip_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    center_image_x: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    center_image_y: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unreviewed", index=True)
    corrected_risk_level: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    reviewer_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    analysis: Mapped["AnalysisJob"] = relationship(back_populates="events")
    reviews: Mapped[list["ReviewRecord"]] = relationship(back_populates="event", cascade="all, delete-orphan")


class ReviewRecord(Base):
    __tablename__ = "review_records"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(ForeignKey("near_miss_events.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_name: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_status: Mapped[str] = mapped_column(String(32), nullable=False)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    corrected_risk_level: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    event: Mapped["NearMissEvent"] = relationship(back_populates="reviews")


class SimulationScenario(Base):
    __tablename__ = "simulation_scenarios"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    scenario_type: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    is_calibrated_site: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approach_speed_kmh: Mapped[float] = mapped_column(Float, nullable=False)
    vehicle_demand_vph: Mapped[int] = mapped_column(Integer, nullable=False)
    motorcycle_share: Mapped[float] = mapped_column(Float, nullable=False)
    pedestrian_demand_pph: Mapped[int] = mapped_column(Integer, nullable=False)
    crossing_protection_type: Mapped[str] = mapped_column(String(64), nullable=False, default="standard_zebra")
    config_params: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    runs: Mapped[list["SimulationRun"]] = relationship(back_populates="scenario", cascade="all, delete-orphan")


class SimulationRun(Base):
    __tablename__ = "simulation_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    scenario_id: Mapped[str] = mapped_column(ForeignKey("simulation_scenarios.id", ondelete="CASCADE"), nullable=False, index=True)
    baseline_run_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    random_seed: Mapped[int] = mapped_column(Integer, nullable=False, default=42)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    sumocfg_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    total_vehicles: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_pedestrians: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    relevant_interactions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    severe_conflicts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    moderate_conflicts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conflict_rate_per_1000: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    mean_ttc_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    mean_pet_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    avg_travel_time_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    avg_delay_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    reduction_vs_baseline_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    trajectory_sample: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    scenario: Mapped["SimulationScenario"] = relationship(back_populates="runs")


class BenchmarkRun(Base):
    __tablename__ = "benchmark_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    benchmark_type: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    model_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    confidence_threshold: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    dataset_label: Mapped[str] = mapped_column(String(128), nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    hardware_info: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class GeneratedReport(Base):
    __tablename__ = "generated_reports"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    analysis_id: Mapped[Optional[str]] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="SET NULL"), nullable=True)
    simulation_run_id: Mapped[Optional[str]] = mapped_column(ForeignKey("simulation_runs.id", ondelete="SET NULL"), nullable=True)
    report_type: Mapped[str] = mapped_column(String(16), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    redacted_faces_plates: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
