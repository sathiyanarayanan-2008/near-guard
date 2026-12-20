# NearGuard AI — Functional Audit & Test Report

**Audit Date:** 2026-12-20  
**Environment:** Windows 11 (`10.0.26300-SP0`), Python `3.12.10`, Node.js / Vite `6.0.3`, Eclipse SUMO `1.21.0`, Ultralytics `8.3.50` (`yolov8n.pt`, 6,396 KB), OpenCV `4.10.0`, SQLite (`backend/data/nearguard.db` initialized via Alembic `057516edec37`).  
**Hardware:** Intel64 Family 6 Model 140 Stepping 1 (8 logical CPUs, 15.4 GB RAM).

---

## 1. Automated Test Suites

| Suite | Command | Result | Scope Covered |
|---|---|---|---|
| **Backend Unit & API Integration** | `cd backend; .\.venv\Scripts\python.exe -m pytest -v` | **16 passed** (0 failed, 88.02s) | Math (homography, speed `m/s * 3.6`, TTC, PET, deduplication, risk classification, ByteTrack occlusion, exposure rate), health/dependencies, upload validation, calibration, protected JWT auth (`LOCAL_DEMO_MODE=false`), sites & benchmarks, live SUMO `compare-pair`, and real YOLOv8 + ByteTrack + review + PDF/CSV/JSON report export (`test_real_yolo_bytetrack_review_and_reports`) |
| **Frontend UI & Component Tests** | `cd frontend; npm.cmd test` | **1 passed** (Vitest `2.1.8`, 6.50s) | `App.test.tsx`: Overview rendering, upload validation, all 10 sidebar pages (`Overview`, `Road Vision`, `Object Tracking`, `Near-Miss Analyzer`, `Risk Intelligence`, `Safety Hotspots`, `Safety Digital Twin`, `Evidence & Reports`, `Benchmarks`, `Settings & About`), report links, and mobile menu button |
| **Frontend Type-Check & Build** | `cd frontend; npm.cmd run build` | **Passed** (16.24s) | `tsc -b && vite build` (`dist/index.html`, `dist/assets/*.css`, `dist/assets/*.js` built with 0 TypeScript or bundler errors) |
| **End-to-End Smoke Verification** | `backend\.venv\Scripts\python.exe scripts\verify_e2e.py` | **Passed** (exit code 0, 79s) | `/api/health`, `/api/system/dependencies`, synthetic AVI upload, valid homography calibration, near-miss fixture benchmark (`F1: 1.0`), detection benchmark (`5` images), and 3-run SUMO comparison |

---

## 2. Live End-to-End Audit Results (Against Running Servers)

Audited against live Uvicorn (`http://127.0.0.1:8000`) + Vite dev proxy (`http://127.0.0.1:5173`) + SQLite database (`alembic upgrade head`):

### 2.1 Road Vision, YOLOv8n Inference, ByteTrack & Calibration
- **Input Video:** `sample_data/fixtures/road_interaction_sample.mp4` (`768x432`, `12.0 FPS`, `147` frames, `12.25s`, `555,584` bytes; extracted from Intel IoT DevKit Apache-2.0 `person-bicycle-car-detection.mp4`).
- **Homography Calibration (`v1-audit`):** 4 non-collinear image-to-ground points (`16m x 10m` plane), `is_valid = true`, `reprojection_error_px = 0.0`, `quality_label = "excellent"`. Collinear points verified as rejected (`is_valid = false`).
- **Conflict Zone:** `"Audit Crossing Zone"` (`pedestrian_crossing`), polygon projected to ground plane.
- **YOLOv8n + ByteTrack Pipeline:**
  - Status: `completed` (`147 / 147` frames)
  - Measured throughput: `13.68 FPS` (run 2) / `15.28 FPS` (run 1); mean `14.48 FPS` across 294 frames
  - Detections (`conf >= 0.35`): `162` total (`pedestrian: 87`, `car: 43`, `bicycle: 29`, `bus: 2`, `motorcycle: 1`)
  - Persistent ByteTrack tracks (`hits >= 2`): `7` tracks (`quality_score` `0.3913` to `0.8844`, `speed_calibrated = true`, calibrated peak speeds `6.40` to `17.00 km/h`)
  - Annotated artifacts: `25` JPEG keyframes + `annotated.mp4` (`5,598,697` bytes)
- **Near-Miss Detection & Human Review:**
  - `11` deduplicated candidate events (`9` pedestrian-involved, including a calibrated `cyclist_pedestrian` interaction at `t = 6.333s` with `TTC = 0.432s`, `min_distance_m = 0.743m`, `max_speed_kmh = 11.44 km/h`, `risk_level = High`, `risk_score = 100.0`).
  - Evidence frame endpoint (`/api/events/{id}/evidence-frame`), `PATCH /api/events/{id}/review` (`confirmed` + audit `ReviewRecord`), and `/api/analyses/{id}/sensitivity` all verified `200 OK`.

### 2.2 Computed Benchmark Results (`/api/benchmarks`)

| Benchmark Type | Dataset / Scope | Measured Output | Target / Caveat |
|---|---|---|---|
| `near_miss_fixtures` | Deterministic Trajectory Fixtures (`n=6`) | `TP=3, FP=0, FN=0, TN=3`, **Precision `1.0`**, **Recall `1.0`**, **F1 `1.0`** | Target F1 `>= 0.80` met on deterministic mathematical fixtures; not held-out field ground truth |
| `object_detection` | `sample_data/annotations/detection_fixtures.json` (`5` real road frames, `12` GT boxes, `conf >= 0.35`) | `TP=11, FP=0, FN=1`, **Precision `1.0`**, **Recall `0.9167`**, **F1 `0.9565`**, elapsed `0.423s` | Missed 1 occluded edge pedestrian (`bus_street.jpg`, conf `0.26 < 0.35`). Small 5-frame validation sample |
| `processing_performance` | Executed Analysis Jobs (`n=2`, `294` total frames) | **Mean `14.48 FPS`** (`20.36s` wall-clock on CPU) | Measured on local CPU (`yolov8n`) |
| `simulation_comparison` | Matched SUMO Runs (`n=4` intervention runs across seeds `42`, `101`, `120s`) | `reductions_pct: []`, `target_met: false` | Baseline had `0` severe (`TTC <= 1.5s`) conflicts; reduction % undefined when baseline severe rate is `0.0` (see Section 2.3) |

### 2.3 Eclipse SUMO + TraCI Digital Twin (`120s`, 420 veh/h, 35% motorcycle, 180 ped/h)

| Scenario | Seed | Veh / Ped | Relevant Interactions | Severe (`TTC <= 1.5s`) | Moderate (`TTC <= 3.0s`) | Severe Rate / 1k | Mean TTC (s) | Mean PET (s) | Avg Delay (s) |
|---|---|---|---|---|---|---|---|---|---|
| Scenario A: Baseline (50 km/h) | 42 | 20 / 6 | 66 | 0 | 11 | 0.0 | 2.580 | 2.000 | 4.80 |
| Scenario B: Speed Mgmt (30 km/h) | 42 | 20 / 6 | 66 | 0 | 6 | 0.0 | 2.812 | 1.900 | 5.12 |
| Scenario C: Signal Crossing (30 km/h) | 42 | 20 / 6 | 51 | 1 | 2 | 19.61 | 2.524 | 0.500 | 15.11 |
| Scenario A: Baseline (50 km/h) | 101 | 20 / 6 | 74 | 0 | 12 | 0.0 | 2.591 | 1.562 | 4.91 |
| Scenario B: Speed Mgmt (30 km/h) | 101 | 20 / 6 | 71 | 1 | 6 | 14.08 | 2.802 | 2.143 | 4.81 |
| Scenario C: Signal Crossing (30 km/h) | 101 | 20 / 6 | 50 | 2 | 4 | 40.00 | 2.510 | 2.000 | 15.11 |

- **Key Observation:** Speed Management reduced moderate conflicts (`11 -> 6` on seed `42`, `12 -> 6` on seed `101`) and raised mean TTC (`2.58s -> 2.81s`), while SUMO's default priority intersection car-following model avoided severe `< 1.5s` baseline conflicts at 420 veh/h (`severe_conflicts = 0`). NearGuard AI reports these simulated results verbatim without fabricating a `>= 20%` severe-conflict reduction.

### 2.4 Reports, Security, Privacy & Persistence
- **Reports (`GET /api/reports/{analysis_id}`):** Verified valid PDF (`3,955` bytes, `%PDF` header), CSV (`6,338` bytes), and JSON (`15,286` bytes).
- **Security:** Verified `/api/auth/login` (bcrypt + HS256 JWT), `/api/auth/me`, and `401 Unauthorized` enforcement when `LOCAL_DEMO_MODE=false`.
- **Privacy:** Verified OpenCV Haar-cascade frontal-face detection & Gaussian blur (`blur_detected_faces` returned `True` on `bus_street.jpg`); license-plate detection remains disabled and explicitly disclaimed.
- **Hotspots:** Verified invalid partial site coordinates return `400`, verified GPS site registration persists and appears in `/api/hotspots`, and unverified sites are never plotted.

---

## 3. Issues Found & Fixed During Audit

1. **SUMO `netconvert` coordinate normalization bug ([sumo_runner.py](file:///c:/Users/Administrator/Desktop/near-guard/backend/app/services/simulation/sumo_runner.py)):** `netconvert` shifted the `(-120..120)` network by `(+120, +120)`, placing the intersection center at `(120, 120)` while TraCI checked `|x|, |y| <= 55` and `<= 12` around `(0, 0)`—producing `0` agents and `0` interactions. Added `--offset.disable-normalization` so the center remains `(0, 0)` and aligns with both conflict evaluation and the frontend `viewBox="-60 -60 120 120"` playback.
2. **SafetyHotspotsPage null-safety crash ([SafetyHotspotsPage.tsx](file:///c:/Users/Administrator/Desktop/near-guard/frontend/src/pages/SafetyHotspotsPage.tsx)):** `hotspots?.image_space_points.length` and `hotspots?.geographic_sites.length` threw `TypeError` if `hotspots` lacked nested arrays during load or failure. Fixed with optional chaining (`?.length ?? 0`).
3. **Report download base URL & JWT auth support ([api.ts](file:///c:/Users/Administrator/Desktop/near-guard/frontend/src/services/api.ts), [OverviewPage.tsx](file:///c:/Users/Administrator/Desktop/near-guard/frontend/src/pages/OverviewPage.tsx), [EvidenceReportsPage.tsx](file:///c:/Users/Administrator/Desktop/near-guard/frontend/src/pages/EvidenceReportsPage.tsx)):** `OverviewPage` lacked `apiUrl(...)` on the PDF link, and plain `<a href>` downloads did not attach `Authorization: Bearer` tokens in protected mode (`LOCAL_DEMO_MODE=false`). Added `api.downloadReport(...)` and authenticated click handling.
4. **Silent error swallowing & file input reset ([NearMissPage.tsx](file:///c:/Users/Administrator/Desktop/near-guard/frontend/src/pages/NearMissPage.tsx), [SafetyHotspotsPage.tsx](file:///c:/Users/Administrator/Desktop/near-guard/frontend/src/pages/SafetyHotspotsPage.tsx), [EvidenceReportsPage.tsx](file:///c:/Users/Administrator/Desktop/near-guard/frontend/src/pages/EvidenceReportsPage.tsx), [RoadVisionPage.tsx](file:///c:/Users/Administrator/Desktop/near-guard/frontend/src/pages/RoadVisionPage.tsx)):** Added error banners on failed review submissions, site registrations, and analysis deletions, plus `fileInputRef` reset after upload.
5. **Sample detection fixtures ([detection_fixtures.json](file:///c:/Users/Administrator/Desktop/near-guard/sample_data/annotations/detection_fixtures.json)):** Replaced geometric OpenCV rectangle placeholders (which yielded `0` YOLO detections) with 5 real road-scene images (`bus_street.jpg` and frames from `person-bicycle-car-detection.mp4`) and created `road_interaction_sample.mp4` (`12.25s`) for real end-to-end inference.

---

## 4. Untested / Blocked Checks & Remaining Limitations

- **Interactive Chrome Browser Visual Inspection (Blocked):** The `browser` subagent could not connect to Chrome DevTools (`DevToolsActivePort` missing—Chrome remote debugging was not active on the host). Therefore, **live pixel-level Chrome rendering, Three.js WebGL runtime rendering in Chrome, and manual 390px mobile viewport visual inspection** were **not** executed in a real browser; UI routing, DOM rendering, and responsive navigation controls were verified via Vitest + JSDOM (`App.test.tsx`) and live HTTP calls through the Vite dev proxy (`http://127.0.0.1:5173`).
- **Privacy Limitation:** Frontal-face blurring uses OpenCV Haar cascades only; profile/distant faces and license plates are not automatically redacted.
- **Digital Twin Calibration:** The SUMO 4-leg intersection is an illustrative synthetic model, not calibrated to physical field signal timings or gap-acceptance distributions.
- **Deployment Note:** Frontend production bundle (`vite build`) emits a chunk-size warning (`1.67 MB` uncompressed, `461.81 KB` gzipped due to Three.js + Recharts + Leaflet). Code-splitting via `React.lazy` is optional post-hackathon polish.

---

## 5. Submission Readiness Assessment

**Ready for Hackathon Research Demonstration** (with the Chrome visual check recommended before live stage demo):
- Backend (`16/16` tests), Frontend (`App.test.tsx` + `tsc -b` + `vite build`), E2E (`verify_e2e.py`), real YOLOv8n + ByteTrack + Homography + TTC/PET, Eclipse SUMO + TraCI, and PDF/CSV/JSON exports all run and pass with real, non-fabricated outputs.
- All disclaimers, uncalibrated-mode safeguards, verified-GPS-only map pinning, and `LOCAL_DEMO_MODE` vs. JWT auth controls are intact and verified.
