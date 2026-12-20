# NearGuard AI — System Architecture

## Overview

NearGuard AI is an advisory proactive road safety intelligence platform built for the **IIT Madras Road Safety Hackathon 2027** (Team Hackers, Easwari Engineering College). It combines computer-vision multi-object tracking, planar homography projection, surrogate conflict analysis (TTC/PET), human-in-the-loop review, and Eclipse SUMO + TraCI counterfactual simulation.

## Repository Layout

```text
near-guard/
├── backend/
│   ├── alembic/                 # Database migrations (SQLite / PostgreSQL)
│   ├── app/
│   │   ├── api/                 # FastAPI routers: system, vision, analyses, intelligence
│   │   ├── core/                # Settings, SQLAlchemy DB session, JWT & bcrypt security
│   │   ├── models/              # 13 SQLAlchemy ORM tables (entities.py)
│   │   ├── schemas/             # Pydantic request/response contracts
│   │   ├── services/
│   │   │   ├── vision/          # Ultralytics YOLOv8n road-user detector
│   │   │   ├── tracking/        # ByteTrack-style 2-stage Kalman + IoU tracker
│   │   │   ├── calibration/     # OpenCV 4-point planar homography & validation
│   │   │   ├── conflicts/       # Surrogate safety metrics (TTC, PET) & deduplication
│   │   │   ├── risk/            # Explainable severity & exposure rate engine
│   │   │   ├── simulation/      # Eclipse SUMO + TraCI digital twin runner
│   │   │   ├── benchmarks/      # Reproducible fixture, FPS, and simulation checks
│   │   │   └── reporting/       # CSV, JSON, and ReportLab PDF export + face blur
│   │   └── workers/             # Asynchronous background video analysis pipeline
│   └── tests/                   # Unit & FastAPI integration tests
├── frontend/
│   ├── src/
│   │   ├── components/          # SidebarLayout, Intersection3DScene (Three.js)
│   │   ├── pages/               # 10 domain views (Overview, Road Vision, Tracking, etc.)
│   │   ├── services/            # Typed API client
│   │   └── types/               # TypeScript contracts mirroring FastAPI schemas
│   └── tests/                   # Vitest + React Testing Library suite
├── simulation/                  # Reference SUMO networks, routes, scenarios & CLI runner
├── sample_data/                 # Synthetic fixtures & detection annotation manifest
├── scripts/                     # Model downloader, fixture generator, E2E verifier
└── documentation/               # Architecture, methodology, safety & ethics docs
```

## End-to-End Pipeline

1. **Video Ingestion (`POST /api/videos/upload`)**: Validates file extension and magic bytes (MP4, AVI, MOV), extracts FPS/resolution/duration via OpenCV, stores video metadata in `video_uploads`.
2. **Homography Calibration (`POST /api/calibrations`)**: Computes a 3x3 planar homography (`cv2.findHomography`) from >=4 non-collinear image-to-ground point pairs, rejects degenerate/collinear mappings, and records reprojection error in pixels.
3. **Background Vision & Conflict Analysis (`POST /api/analyses/start`)**:
   - **Detection**: Ultralytics YOLOv8n detects COCO road classes (`person` -> `pedestrian`, `bicycle`, `car`, `motorcycle`, `bus`, `truck`).
   - **Tracking**: `ByteTrack`-style two-stage Kalman + IoU tracker assigns persistent track IDs, logs missing/occluded frames, and computes per-track quality scores.
   - **Ground Projection**: Projects bottom-center bounding-box anchor points into metric ground coordinates `(x_m, y_m)` when a valid calibration exists, and estimates ground velocity `(vx, vy)` and speed (km/h).
   - **Conflict Engine**: Evaluates relevant VRU-involving pairs (`vehicle_pedestrian`, `motorcycle_pedestrian`, `cyclist_pedestrian`, `motorcycle_vehicle`, `cyclist_vehicle`) using constant-velocity TTC and conflict-zone PET, then deduplicates consecutive frames into discrete events.
   - **Evidence Extraction**: Saves annotated video keyframes and event snapshot frames.
4. **Human-in-the-Loop Review (`PATCH /api/events/{event_id}/review`)**: Reviewers confirm, reject, or adjust severity with audit records persisted in `review_records`.
5. **Safety Digital Twin (`POST /api/simulations/run-pair`)**: Dynamically builds a 4-leg urban intersection via `netconvert` and executes matched-seed Baseline vs. Speed Management vs. Signalized Crossing Protection runs in Eclipse SUMO via TraCI.
6. **Reporting (`POST /api/reports/generate`)**: Exports structured CSV, JSON, and ReportLab PDF safety audit reports, with optional best-effort frontal-face Gaussian blur on exported evidence frames.

## Database Schema

All entities are defined in `backend/app/models/entities.py` and managed via Alembic (`backend/alembic/versions/`):
- `users`, `road_sites`, `cameras`, `video_uploads`, `camera_calibrations`, `conflict_zones`
- `analysis_jobs`, `object_tracks`, `track_observations`, `near_miss_events`, `review_records`
- `simulation_scenarios`, `simulation_runs`, `benchmark_runs`, `generated_reports`
