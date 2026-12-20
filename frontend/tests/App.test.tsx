import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../src/App';

const mockSummary = {
  total_analyses_completed: 1,
  total_videos_uploaded: 1,
  processed_video_duration_sec: 4.5,
  total_detections: 18,
  class_distribution: { pedestrian: 6, motorcycle: 6, car: 6 },
  total_relevant_interactions: 4,
  near_miss_candidates: 1,
  confirmed_conflicts: 0,
  unreviewed_events: 1,
  rejected_events: 0,
  uncertain_events: 0,
  confirmed_severe_rate_per_1000: null,
  identified_risk_zones: [{ zone: 'Primary Crossing', count: 1 }],
  latest_simulations: [],
  latest_benchmarks: [],
  recommendations: [
    {
      id: 'ped-crossing-audit',
      title: 'Pedestrian crossing safety audit recommended',
      rationale: 'Observed pedestrian-involved conflict.',
      evidence_summary: '1 event',
      severity: 'moderate',
    },
  ],
  disclaimer: 'Advisory road safety research prototype.',
};

const mockAnalysis = {
  id: 'analysis_12345678',
  video_id: 'video_123',
  calibration_id: null,
  conflict_zone_id: null,
  status: 'completed',
  progress_pct: 100,
  processed_frames: 45,
  total_frames: 45,
  processing_fps: 12.5,
  elapsed_seconds: 3.6,
  model_name: 'yolov8n',
  model_version: 'ultralytics-8.3.50',
  confidence_threshold: 0.35,
  risk_thresholds: {
    ttc_high_sec: 1.5,
    ttc_moderate_sec: 3.0,
    pet_high_sec: 1.0,
    pet_moderate_sec: 2.5,
    prediction_horizon_sec: 4.0,
    collision_distance_m: 2.0,
    uncalibrated_distance_px: 85.0,
    min_track_quality: 0.35,
  },
  is_calibrated: false,
  detection_counts: { total_detections: 18, unique_tracks: 3 },
  class_distribution: { pedestrian: 6, motorcycle: 6, car: 6 },
  relevant_interactions_count: 4,
  annotated_video_path: null,
  error_message: null,
  created_at: new Date().toISOString(),
  started_at: new Date().toISOString(),
  completed_at: new Date().toISOString(),
};

describe('NearGuard AI Dashboard', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/api/health')) {
          return new Response(
            JSON.stringify({
              status: 'ok',
              app_name: 'NearGuard AI',
              environment: 'development',
              local_demo_mode: true,
              database_connected: true,
              timestamp: new Date().toISOString(),
            }),
            { status: 200 }
          );
        }
        if (url.includes('/api/dashboard/summary')) {
          return new Response(JSON.stringify(mockSummary), { status: 200 });
        }
        if (url.includes('/api/analyses') && !url.includes('/keyframes') && !url.includes('/tracks') && !url.includes('/sensitivity')) {
          return new Response(JSON.stringify([mockAnalysis]), { status: 200 });
        }
        if (url.includes('/keyframes')) {
          return new Response(JSON.stringify({ analysis_id: 'analysis_12345678', keyframes: [] }), { status: 200 });
        }
        if (url.includes('/api/system/dependencies')) {
          return new Response(
            JSON.stringify({
              opencv: { name: 'OpenCV', available: true, version: '4.10.0', details: 'Ready', setup_hint: null },
              yolo_model: { name: 'YOLOv8', available: true, version: 'yolov8n', details: 'Ready', setup_hint: null },
              sumo: { name: 'Eclipse SUMO', available: true, version: '1.21.0', details: 'Ready', setup_hint: null },
              traci: { name: 'TraCI', available: true, version: '1.21.0', details: 'Ready', setup_hint: null },
              database: { name: 'Database', available: true, version: null, details: 'SQLite', setup_hint: null },
              face_plate_redaction: { name: 'Redaction', available: true, version: 'Haar', details: 'Faces only', setup_hint: null },
            }),
            { status: 200 }
          );
        }
        if (url.includes('/api/hotspots')) {
          return new Response(
            JSON.stringify({
              cameras: ['CAM-01'],
              analyses_count: 1,
              total_relevant_interactions: 4,
              confirmed_severe_conflicts: 0,
              severe_conflict_rate_per_1000: null,
              rate_status: 'Insufficient data',
              risk_distribution: { High: 0, Moderate: 1, Low: 0, 'Insufficient evidence': 0 },
              interaction_categories: {},
              zone_summary: [],
              time_trends: [],
              image_space_points: [],
              geographic_sites: [],
              geo_note: 'Verified sites only.',
            }),
            { status: 200 }
          );
        }
        return new Response(JSON.stringify([]), { status: 200 });
      })
    );
  });

  it('renders landing overview, navigates pages, and checks report exports & upload validation', async () => {
    render(<App />);
    expect(screen.getAllByText(/NearGuard AI/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/Conceptual Illustration Only/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText(/Pedestrian crossing safety audit recommended/i)).toBeInTheDocument();
    });

    const user = userEvent.setup();

    // Navigate to Road Vision and verify upload validation error when no file selected
    await user.click(screen.getByRole('button', { name: /Road Vision/i }));
    expect(screen.getByText(/Upload Authorized Road Footage/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Upload Video/i }));
    expect(screen.getByText(/Select an MP4, AVI, or MOV road video first/i)).toBeInTheDocument();

    // Navigate to Object Tracking (calibration empty state)
    await user.click(screen.getByRole('button', { name: /Object Tracking/i }));
    expect(screen.getByText(/Homography Calibration & Conflict Zone/i)).toBeInTheDocument();

    // Navigate to Near-Miss Analyzer (empty queue state)
    await user.click(screen.getByRole('button', { name: /Near-Miss Analyzer/i }));
    expect(screen.getByText(/No events in this queue/i)).toBeInTheDocument();

    // Navigate to Risk Intelligence & Safety Hotspots
    await user.click(screen.getByRole('button', { name: /Risk Intelligence/i }));
    expect(screen.getByText(/Transparent Heuristic Risk Methodology/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Safety Hotspots/i }));
    expect(screen.getByText(/Image-Space Conflict Hotspot Overlay/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Geographic Sites \(Verified GPS\)/i }));
    expect(screen.getByText(/Verified Road Site Locations/i)).toBeInTheDocument();

    // Navigate to Evidence & Reports and verify PDF/CSV/JSON export links
    await user.click(screen.getByRole('button', { name: /Evidence & Reports/i }));
    expect(screen.getByRole('link', { name: /PDF/i })).toHaveAttribute('href', '/api/reports/analysis_12345678?format=pdf');
    expect(screen.getByRole('link', { name: /CSV/i })).toHaveAttribute('href', '/api/reports/analysis_12345678?format=csv');
    expect(screen.getByRole('link', { name: /JSON/i })).toHaveAttribute('href', '/api/reports/analysis_12345678?format=json');

    // Navigate to Benchmarks, Digital Twin & Settings
    await user.click(screen.getByRole('button', { name: /Benchmarks/i }));
    expect(screen.getByText(/Safety Benchmarking & Reproducible Validation/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Safety Digital Twin/i }));
    expect(screen.getByText(/Eclipse SUMO \+ TraCI Safety Digital Twin/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Settings & About/i }));
    expect(screen.getByText(/Runtime Dependency Health Checks/i)).toBeInTheDocument();

    // Mobile drawer button exists for responsive layout
    expect(screen.getByRole('button', { name: /Open navigation/i })).toBeInTheDocument();
  });
});
