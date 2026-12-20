"""Pydantic API schemas for NearGuard AI."""

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator


class HealthResponse(BaseModel):
    status: str
    app_name: str
    environment: str
    local_demo_mode: bool
    database_connected: bool
    timestamp: datetime


class DependencyStatus(BaseModel):
    name: str
    available: bool
    version: Optional[str] = None
    details: str
    setup_hint: Optional[str] = None


class SystemDependenciesResponse(BaseModel):
    opencv: DependencyStatus
    yolo_model: DependencyStatus
    sumo: DependencyStatus
    traci: DependencyStatus
    database: DependencyStatus
    face_plate_redaction: DependencyStatus


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str


class LoginRequest(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=4, max_length=128)


class RoadSiteCreate(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    city: Optional[str] = Field(default=None, max_length=128)
    description: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    coordinates_verified: bool = False


class RoadSiteOut(BaseModel):
    id: str
    name: str
    city: Optional[str]
    description: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    coordinates_verified: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class VideoOut(BaseModel):
    id: str
    original_filename: str
    file_size_bytes: int
    fps: float
    duration_seconds: float
    width: int
    height: int
    frame_count: int
    source_type: str
    camera_identifier: str
    site_label: Optional[str]
    site_id: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class CalibrationCreate(BaseModel):
    video_id: Optional[str] = None
    camera_id: Optional[str] = None
    version: str = Field(default="v1", max_length=32)
    image_points: list[list[float]] = Field(min_length=4)
    ground_points: list[list[float]] = Field(min_length=4)
    notes: Optional[str] = None

    @field_validator("image_points", "ground_points")
    @classmethod
    def check_2d_points(cls, pts: list[list[float]]) -> list[list[float]]:
        for pt in pts:
            if len(pt) != 2:
                raise ValueError("Each calibration point must have exactly 2 coordinates [x, y].")
        return pts


class CalibrationOut(BaseModel):
    id: str
    video_id: Optional[str]
    camera_id: Optional[str]
    version: str
    image_points: list[list[float]]
    ground_points: list[list[float]]
    homography_matrix: Optional[list[list[float]]]
    reprojection_error_px: Optional[float]
    is_valid: bool
    quality_label: str
    notes: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class ConflictZoneCreate(BaseModel):
    video_id: str
    name: str = Field(min_length=2, max_length=128)
    zone_type: str = Field(default="pedestrian_crossing", max_length=64)
    polygon_image: list[list[float]] = Field(min_length=3)


class ConflictZoneOut(BaseModel):
    id: str
    video_id: Optional[str]
    name: str
    zone_type: str
    polygon_image: list[list[float]]
    polygon_ground: Optional[list[list[float]]]
    created_at: datetime

    model_config = {"from_attributes": True}


class RiskThresholdsConfig(BaseModel):
    ttc_high_sec: float = Field(default=1.5, gt=0.1, le=10.0)
    ttc_moderate_sec: float = Field(default=3.0, gt=0.2, le=15.0)
    pet_high_sec: float = Field(default=1.0, gt=0.0, le=10.0)
    pet_moderate_sec: float = Field(default=2.5, gt=0.1, le=15.0)
    prediction_horizon_sec: float = Field(default=4.0, gt=0.5, le=15.0)
    collision_distance_m: float = Field(default=2.0, gt=0.3, le=10.0)
    uncalibrated_distance_px: float = Field(default=85.0, gt=10.0, le=500.0)
    min_track_quality: float = Field(default=0.35, ge=0.0, le=1.0)


class AnalysisCreate(BaseModel):
    video_id: str
    calibration_id: Optional[str] = None
    conflict_zone_id: Optional[str] = None
    confidence_threshold: float = Field(default=0.35, ge=0.1, le=0.95)
    frame_stride: int = Field(default=1, ge=1, le=5)
    risk_thresholds: RiskThresholdsConfig = Field(default_factory=RiskThresholdsConfig)


class AnalysisOut(BaseModel):
    id: str
    video_id: str
    calibration_id: Optional[str]
    conflict_zone_id: Optional[str]
    status: str
    progress_pct: float
    processed_frames: int
    total_frames: int
    processing_fps: Optional[float]
    elapsed_seconds: Optional[float]
    model_name: str
    model_version: str
    confidence_threshold: float
    risk_thresholds: dict[str, Any]
    is_calibrated: bool
    detection_counts: dict[str, Any]
    class_distribution: dict[str, Any]
    relevant_interactions_count: int
    annotated_video_path: Optional[str]
    error_message: Optional[str]
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]

    model_config = {"from_attributes": True}


class AnalysisProgressOut(BaseModel):
    id: str
    status: str
    progress_pct: float
    processed_frames: int
    total_frames: int
    processing_fps: Optional[float]
    elapsed_seconds: Optional[float]
    error_message: Optional[str]


class TrackObservationOut(BaseModel):
    frame_index: int
    timestamp_sec: float
    bbox_x1: float
    bbox_y1: float
    bbox_x2: float
    bbox_y2: float
    ground_x: Optional[float]
    ground_y: Optional[float]
    velocity_x: Optional[float]
    velocity_y: Optional[float]
    speed_kmh: Optional[float]
    confidence: float
    is_interpolated: bool

    model_config = {"from_attributes": True}


class ObjectTrackOut(BaseModel):
    id: str
    analysis_id: str
    tracker_track_id: int
    class_name: str
    avg_confidence: float
    first_frame: int
    last_frame: int
    frame_count: int
    missing_frames: int
    quality_score: float
    occlusion_flag: bool
    max_speed_kmh: Optional[float]
    speed_calibrated: bool
    observations: list[TrackObservationOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class NearMissEventOut(BaseModel):
    id: str
    analysis_id: str
    conflict_zone_id: Optional[str]
    zone_name: str
    timestamp_sec: float
    start_sec: float
    end_sec: float
    evidence_frame_index: int
    track_a_id: int
    track_b_id: int
    class_a: str
    class_b: str
    interaction_category: str
    ttc_min_sec: Optional[float]
    pet_sec: Optional[float]
    overlapping_occupancy: bool
    min_distance_m: Optional[float]
    min_distance_px: Optional[float]
    max_speed_kmh: Optional[float]
    is_calibrated: bool
    risk_level: str
    risk_score: float
    explanation: str
    quality_flags: dict[str, Any]
    model_name: str
    model_version: str
    calibration_version: str
    risk_thresholds: dict[str, Any]
    evidence_frame_path: Optional[str]
    evidence_clip_path: Optional[str]
    center_image_x: Optional[float]
    center_image_y: Optional[float]
    review_status: str
    corrected_risk_level: Optional[str]
    reviewer_notes: Optional[str]
    reviewed_by: Optional[str]
    reviewed_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class EventReviewRequest(BaseModel):
    review_status: str = Field(pattern="^(confirmed|rejected|uncertain|unreviewed)$")
    corrected_risk_level: Optional[str] = Field(default=None, pattern="^(Low|Moderate|High|Insufficient evidence)$")
    reviewer_notes: Optional[str] = Field(default=None, max_length=2000)
    reviewer_name: Optional[str] = Field(default=None, max_length=64)


class SimulationCreateRequest(BaseModel):
    name: str = Field(default="Illustrative Intersection Safety Twin", max_length=128)
    scenario_type: str = Field(pattern="^(baseline|speed_management|crossing_protection)$")
    approach_speed_kmh: float = Field(default=50.0, ge=15.0, le=90.0)
    vehicle_demand_vph: int = Field(default=420, ge=60, le=1800)
    motorcycle_share: float = Field(default=0.35, ge=0.0, le=0.85)
    pedestrian_demand_pph: int = Field(default=180, ge=20, le=1000)
    random_seed: int = Field(default=42, ge=1, le=999999)
    duration_sec: int = Field(default=300, ge=60, le=900)
    baseline_run_id: Optional[str] = None


class SimulationPairRequest(BaseModel):
    approach_speed_baseline_kmh: float = Field(default=50.0, ge=20.0, le=90.0)
    approach_speed_intervention_kmh: float = Field(default=30.0, ge=15.0, le=70.0)
    vehicle_demand_vph: int = Field(default=420, ge=60, le=1800)
    motorcycle_share: float = Field(default=0.35, ge=0.0, le=0.85)
    pedestrian_demand_pph: int = Field(default=180, ge=20, le=1000)
    seeds: list[int] = Field(default_factory=lambda: [42, 101], min_length=1, max_length=5)
    duration_sec: int = Field(default=300, ge=60, le=900)
    include_crossing_protection: bool = True


class SimulationRunOut(BaseModel):
    id: str
    scenario_id: str
    scenario_name: Optional[str] = None
    scenario_type: Optional[str] = None
    baseline_run_id: Optional[str]
    random_seed: int
    status: str
    total_vehicles: int
    total_pedestrians: int
    relevant_interactions: int
    severe_conflicts: int
    moderate_conflicts: int
    conflict_rate_per_1000: Optional[float]
    mean_ttc_sec: Optional[float]
    mean_pet_sec: Optional[float]
    avg_travel_time_sec: Optional[float]
    avg_delay_sec: Optional[float]
    reduction_vs_baseline_pct: Optional[float]
    trajectory_sample: list[dict[str, Any]]
    error_message: Optional[str]
    executed_at: datetime

    model_config = {"from_attributes": True}


class BenchmarkCreateRequest(BaseModel):
    benchmark_type: str = Field(pattern="^(object_detection|near_miss_fixtures|processing_performance|simulation_comparison)$")
    confidence_threshold: float = Field(default=0.35, ge=0.1, le=0.95)
    video_id: Optional[str] = None


class BenchmarkRunOut(BaseModel):
    id: str
    benchmark_type: str
    name: str
    model_name: Optional[str]
    confidence_threshold: Optional[float]
    dataset_label: str
    metrics: dict[str, Any]
    hardware_info: dict[str, Any]
    status: str
    notes: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}
