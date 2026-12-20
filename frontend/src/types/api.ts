export interface DependencyStatus {
  name: string;
  available: boolean;
  version: string | null;
  details: string;
  setup_hint: string | null;
}

export interface SystemDependenciesResponse {
  opencv: DependencyStatus;
  yolo_model: DependencyStatus;
  sumo: DependencyStatus;
  traci: DependencyStatus;
  database: DependencyStatus;
  face_plate_redaction: DependencyStatus;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  environment: string;
  local_demo_mode: boolean;
  database_connected: boolean;
  timestamp: string;
}

export interface RoadSite {
  id: string;
  name: string;
  city: string | null;
  description: string | null;
  latitude: number | null;
  longitude: number | null;
  coordinates_verified: boolean;
  created_at: string;
}

export interface VideoUpload {
  id: string;
  original_filename: string;
  file_size_bytes: number;
  fps: number;
  duration_seconds: number;
  width: number;
  height: number;
  frame_count: number;
  source_type: 'recorded_video' | 'synthetic_test';
  camera_identifier: string;
  site_label: string | null;
  site_id: string | null;
  created_at: string;
}

export interface Calibration {
  id: string;
  video_id: string | null;
  camera_id: string | null;
  version: string;
  image_points: number[][];
  ground_points: number[][];
  homography_matrix: number[][] | null;
  reprojection_error_px: number | null;
  is_valid: boolean;
  quality_label: string;
  notes: string | null;
  created_at: string;
}

export interface ConflictZone {
  id: string;
  video_id: string | null;
  name: string;
  zone_type: string;
  polygon_image: number[][];
  polygon_ground: number[][] | null;
  created_at: string;
}

export interface RiskThresholdsConfig {
  ttc_high_sec: number;
  ttc_moderate_sec: number;
  pet_high_sec: number;
  pet_moderate_sec: number;
  prediction_horizon_sec: number;
  collision_distance_m: number;
  uncalibrated_distance_px: number;
  min_track_quality: number;
}

export interface AnalysisJob {
  id: string;
  video_id: string;
  calibration_id: string | null;
  conflict_zone_id: string | null;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
  progress_pct: number;
  processed_frames: number;
  total_frames: number;
  processing_fps: number | null;
  elapsed_seconds: number | null;
  model_name: string;
  model_version: string;
  confidence_threshold: number;
  risk_thresholds: RiskThresholdsConfig;
  is_calibrated: boolean;
  detection_counts: { total_detections?: number; unique_tracks?: number };
  class_distribution: Record<string, number>;
  relevant_interactions_count: number;
  annotated_video_path: string | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface TrackObservation {
  frame_index: number;
  timestamp_sec: number;
  bbox_x1: number;
  bbox_y1: number;
  bbox_x2: number;
  bbox_y2: number;
  ground_x: number | null;
  ground_y: number | null;
  velocity_x: number | null;
  velocity_y: number | null;
  speed_kmh: number | null;
  confidence: number;
  is_interpolated: boolean;
}

export interface ObjectTrack {
  id: string;
  analysis_id: string;
  tracker_track_id: number;
  class_name: string;
  avg_confidence: number;
  first_frame: number;
  last_frame: number;
  frame_count: number;
  missing_frames: number;
  quality_score: number;
  occlusion_flag: boolean;
  max_speed_kmh: number | null;
  speed_calibrated: boolean;
  observations: TrackObservation[];
}

export interface NearMissEvent {
  id: string;
  analysis_id: string;
  conflict_zone_id: string | null;
  zone_name: string;
  timestamp_sec: number;
  start_sec: number;
  end_sec: number;
  evidence_frame_index: number;
  track_a_id: number;
  track_b_id: number;
  class_a: string;
  class_b: string;
  interaction_category: string;
  ttc_min_sec: number | null;
  pet_sec: number | null;
  overlapping_occupancy: boolean;
  min_distance_m: number | null;
  min_distance_px: number | null;
  max_speed_kmh: number | null;
  is_calibrated: boolean;
  risk_level: 'Low' | 'Moderate' | 'High' | 'Insufficient evidence';
  risk_score: number;
  explanation: string;
  quality_flags: Record<string, unknown>;
  model_name: string;
  model_version: string;
  calibration_version: string;
  risk_thresholds: RiskThresholdsConfig;
  evidence_frame_path: string | null;
  center_image_x: number | null;
  center_image_y: number | null;
  review_status: 'unreviewed' | 'confirmed' | 'rejected' | 'uncertain';
  corrected_risk_level: string | null;
  reviewer_notes: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  created_at: string;
}

export interface SimulationRun {
  id: string;
  scenario_id: string;
  scenario_name?: string;
  scenario_type?: string;
  baseline_run_id: string | null;
  random_seed: number;
  status: string;
  total_vehicles: number;
  total_pedestrians: number;
  relevant_interactions: number;
  severe_conflicts: number;
  moderate_conflicts: number;
  conflict_rate_per_1000: number | null;
  mean_ttc_sec: number | null;
  mean_pet_sec: number | null;
  avg_travel_time_sec: number | null;
  avg_delay_sec: number | null;
  reduction_vs_baseline_pct: number | null;
  trajectory_sample: Array<{
    time_sec: number;
    agents: Array<{
      id: string;
      class_name: string;
      x: number;
      y: number;
      vx: number;
      vy: number;
    }>;
  }>;
  error_message: string | null;
  executed_at: string;
}

export interface BenchmarkRun {
  id: string;
  benchmark_type: string;
  name: string;
  model_name: string | null;
  confidence_threshold: number | null;
  dataset_label: string;
  metrics: Record<string, unknown>;
  hardware_info: Record<string, unknown>;
  status: string;
  notes: string | null;
  created_at: string;
}

export interface DashboardSummary {
  total_analyses_completed: number;
  total_videos_uploaded: number;
  processed_video_duration_sec: number;
  total_detections: number;
  class_distribution: Record<string, number>;
  total_relevant_interactions: number;
  near_miss_candidates: number;
  confirmed_conflicts: number;
  unreviewed_events: number;
  rejected_events: number;
  uncertain_events: number;
  confirmed_severe_rate_per_1000: number | null;
  identified_risk_zones: Array<{ zone: string; count: number }>;
  latest_simulations: Array<{
    id: string;
    scenario_name: string;
    scenario_type: string;
    random_seed: number;
    severe_conflicts: number;
    conflict_rate_per_1000: number | null;
    reduction_vs_baseline_pct: number | null;
    executed_at: string;
  }>;
  latest_benchmarks: Array<{
    id: string;
    benchmark_type: string;
    name: string;
    metrics: Record<string, unknown>;
    created_at: string;
  }>;
  recommendations: Array<{
    id: string;
    title: string;
    rationale: string;
    evidence_summary: string;
    severity: string;
  }>;
  disclaimer: string;
}

export interface HotspotsResponse {
  cameras: string[];
  analyses_count: number;
  total_relevant_interactions: number;
  confirmed_severe_conflicts: number;
  severe_conflict_rate_per_1000: number | null;
  rate_status: string;
  risk_distribution: Record<string, number>;
  interaction_categories: Record<string, number>;
  zone_summary: Array<{ zone_name: string; total: number; high: number; confirmed: number }>;
  time_trends: Array<{ bucket_sec: number; events: number }>;
  image_space_points: Array<{
    event_id: string;
    x_norm: number;
    y_norm: number;
    risk_level: string;
    review_status: string;
    category: string;
  }>;
  geographic_sites: Array<{
    site_id: string;
    name: string;
    city: string | null;
    latitude: number;
    longitude: number;
    coordinates_verified: boolean;
  }>;
  geo_note: string;
}
