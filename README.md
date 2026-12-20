# NearGuard AI — Proactive Near-Miss Detection & Road Safety Intelligence

> **Advisory Research Prototype Notice:** NearGuard AI is an advisory road safety analytics and counterfactual simulation prototype created for the **IIT Madras Road Safety Hackathon 2027**. It is **not** a certified collision-avoidance system, law-enforcement tool, or automated traffic-signal controller.

---

## 1. Theme and Problem

- **Hackathon Theme:** *Protecting Two-Wheeler Riders and Pedestrians* (IIT Madras Road Safety Hackathon 2027).
- **Problem:** Mixed urban traffic in India exposes pedestrians, cyclists, and two-wheeler riders to high-severity conflicts at intersections and crossings long before fatal crashes are logged in lagging police crash records. Conventional post-crash statistics wait for injuries to occur and rarely provide frame-level surrogate safety diagnostics or counterfactual pre-deployment tests for low-cost engineering interventions.

## 2. Solution Overview

**NearGuard AI** ("Detect the danger before it becomes a disaster") turns authorized roadside video into structured, human-reviewable near-miss intelligence paired with an Eclipse SUMO Safety Digital Twin:

- **Proactive Surrogate Safety Detection:** Detects and tracks pedestrians, bicycles, motorcycles, cars, buses, and trucks; projects trajectories onto a calibrated ground plane; and computes Time-to-Collision (TTC) and conflict-zone Post-Encroachment Time (PET).
- **Transparent, Unfabricated Risk Scoring:** Labels every candidate interaction (`High`, `Moderate`, `Low`, or `Insufficient evidence`) with an inspectable explanation, track-quality flags, and calibration status. Uncalibrated cameras never fabricate `km/h` speeds or metric TTC distances.
- **Human-in-the-Loop Verification & Privacy-Conscious Reports:** Reviewers confirm, reject, or adjust severity with an immutable audit log (`ReviewRecord`) and export PDF, CSV, and JSON reports (with best-effort OpenCV Haar-cascade frontal-face blur on saved evidence frames).
- **Counterfactual SUMO + TraCI Digital Twin:** Compares matched-seed Baseline, Speed Management, and Signalized Crossing Protection scenarios before field trials.

## 3. How It Works

```text
Authorized Video (.mp4/.avi/.mov)
   └─▶ YOLOv8n Road-User Detector (COCO road classes)
          └─▶ ByteTrack 2-Stage Kalman + IoU Tracker (persistent IDs & track quality)
                 └─▶ OpenCV 4-Point Planar Homography (optional; explicit uncalibrated fallback)
                        └─▶ TTC / Conflict-Zone PET Engine + Deduplication
                               └─▶ Explainable Risk Classifier + Evidence Frame Vault
                                      ├─▶ Human Review Queue (Confirm / Reject / Uncertain)
                                      ├─▶ Image-Space & Verified-GPS Hotspot Analytics
                                      └─▶ PDF / CSV / JSON Safety Audit Reports

Counterfactual Safety Digital Twin:
   netconvert (4-leg mixed-VRU network) ─▶ Eclipse SUMO + TraCI ─▶ Matched-Seed TTC/PET/Delay Comparison
```

Detailed references:
- [System Architecture](documentation/ARCHITECTURE.md)
- [Surrogate Safety & Simulation Methodology](documentation/METHODOLOGY.md)
- [Safety, Privacy & Responsible AI Notice](documentation/SAFETY_AND_ETHICS.md)
- [Functional Audit & Benchmark Test Report](documentation/TEST_REPORT.md)

## 4. Setup and Run

### A. Local Development (Evaluator Setup)

**Prerequisites:** Python `3.12+`, Node.js `20+`. (Eclipse SUMO `1.21.0` and `traci` install automatically via `backend/requirements.txt`.)

1. **Configure Environment (optional for local demo):**
   ```powershell
   Copy-Item .env.example .env
   ```
2. **Backend Setup & Model/Sample Preparation:**
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   cd ..
   .\backend\.venv\Scripts\python.exe scripts\download_models.py
   .\backend\.venv\Scripts\python.exe scripts\generate_sample_data.py
   ```
3. **Initialize Database & Start Backend (`http://127.0.0.1:8000`):**
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m alembic upgrade head
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
4. **Start Frontend (`http://127.0.0.1:5173`):**
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
   *(Vite proxies `/api/*` to `http://127.0.0.1:8000` during local development.)*

5. **Run Verification Suites:**
   ```powershell
   # Backend unit + integration tests (16 tests)
   cd backend; .\.venv\Scripts\python.exe -m pytest -v

   # Frontend tests + TypeScript & Vite production build
   cd frontend; npm test; npm run build

   # End-to-end API + YOLO + SUMO smoke check
   .\backend\.venv\Scripts\python.exe scripts\verify_e2e.py
   ```

> **Protected Mode Credentials:** When `LOCAL_DEMO_MODE=false`, sign in via `/api/auth/login` (or Settings & About) using the default local reviewer account created on startup: `reviewer` / `nearguard-demo-2027` (change before any public deployment).

### B. Production Deployment (Vercel + Docker Backend)

- **Frontend (Vercel):**
  - Root directory: `frontend` (configured via [frontend/vercel.json](frontend/vercel.json)).
  - Set `VITE_API_BASE_URL` in Vercel Project Settings to your deployed backend HTTPS origin (see [frontend/.env.example](frontend/.env.example)).
- **Backend (Docker):**
  - Build and run using [backend/Dockerfile](backend/Dockerfile) and [docker-compose.yml](docker-compose.yml):
    ```bash
    docker compose up --build -d
    ```
  - Set `LOCAL_DEMO_MODE=false`, a strong `SECRET_KEY`, `CORS_ORIGINS=https://<your-vercel-domain>`, and `DATABASE_URL` (PostgreSQL or persistent SQLite volume).

## 5. Data or Components

- **Sample Data & Fixtures (`sample_data/`):**
  - `sample_data/fixtures/road_interaction_sample.mp4`: 12.25s (`768x432`, `12.0 FPS`, `147` frames) road clip extracted from Intel IoT DevKit Apache-2.0 `person-bicycle-car-detection.mp4` for real YOLOv8n + ByteTrack verification.
  - `sample_data/fixtures/synthetic_intersection.avi`: Deterministic geometric test clip generated by `scripts/generate_sample_data.py`.
  - `sample_data/annotations/detection_fixtures.json`: 5 real road-scene images (`bus_street.jpg` from Ultralytics assets + 4 frames from `person-bicycle-car-detection.mp4`) with 12 labeled road-user boxes.
- **SUMO Reference Assets (`simulation/`):** `intersection_4leg.{nod,edg,con}.xml`, `mixed_vru_demand.rou.xml`, `default_interventions.json`, and CLI runner `simulation/scripts/run_sumo_comparison.py`.
- **Model & Library Credits:**
  - **Ultralytics YOLOv8n** (`ultralytics==8.3.50`, `yolov8n.pt`, COCO classes mapped to `pedestrian`, `bicycle`, `car`, `motorcycle`, `bus`, `truck`).
  - **ByteTrack** two-stage Kalman + Hungarian IoU association implementation (`backend/app/services/tracking/bytetrack.py`).
  - **OpenCV** (`opencv-python==4.10.0.84`) for frame decoding, planar homography, and Haar-cascade frontal-face blur.
  - **Eclipse SUMO (`1.21.0`) & TraCI** for counterfactual traffic/VRU simulation.
  - **FastAPI, SQLAlchemy, Alembic, ReportLab, React 18, Three.js / R3F, Recharts, Leaflet / OpenStreetMap.**

## 6. Results

All numbers below were directly measured on Windows 11 (8 logical CPUs, 15.4 GB RAM) and documented in [TEST_REPORT.md](documentation/TEST_REPORT.md):

- **Automated Test Suites:** Backend `16/16` tests passed (`pytest -v`, 88.02s); Frontend Vitest (`App.test.tsx`) passed; `tsc -b && vite build` passed; `scripts/verify_e2e.py` passed.
- **Near-Miss Fixture Benchmark (`n=6` deterministic trajectory cases):** `TP=3, FP=0, FN=0, TN=3` — **Precision `1.0`, Recall `1.0`, F1 `1.0`** (meets `>= 0.80` fixture target; deterministic math fixtures, not field ground truth).
- **YOLOv8n Detection Benchmark (`5` sample road frames, `12` GT boxes, `conf >= 0.35`):** `TP=11, FP=0, FN=1` — **Precision `1.0`, Recall `0.9167`, F1 `0.9565`** (`0.423s`).
- **Live Road Video Pipeline (`road_interaction_sample.mp4`, `147` frames):** Completed at **`13.68–15.28 FPS`** on CPU (mean `14.48 FPS`), logging `162` detections, `7` persistent ByteTrack tracks with calibrated speeds (`6.40–17.00 km/h`), `11` deduplicated candidate conflicts (including `cyclist_pedestrian` `TTC=0.432s`, `0.743m`), and valid PDF/CSV/JSON exports.
- **SUMO Digital Twin (`120s`, 420 veh/h, 35% motorcycle, 180 ped/h, seeds `42` & `101`):**
  - Speed Management (`30 km/h`) reduced moderate (`1.5s < TTC <= 3.0s`) conflicts from `11 -> 6` (seed `42`) and `12 -> 6` (seed `101`) and increased mean TTC (`2.58s -> 2.81s`).
  - Baseline severe (`TTC <= 1.5s`) count was `0` under SUMO's default priority intersection gap-acceptance rules, so severe-conflict reduction % is reported as `N/A` rather than fabricated.

### Safety & Known Limitations
- Advisory prototype only; final infrastructure decisions belong to qualified road safety engineers.
- Frontal-face blurring uses OpenCV Haar cascades only; license plates and non-frontal faces are **not** redacted, so complete anonymization is never claimed.
- Live Chrome DevTools visual inspection was blocked on the audit host (`DevToolsActivePort` unavailable); UI routing and components were verified via Vitest + JSDOM and live Vite proxy HTTP checks.

## 7. Demo and Pitch Links

- **GitHub Repository:** https://github.com/sathiyanarayanan-2008/near-guard
- **2-Minute Demonstration Video Script:** [documentation/DEMO_SCRIPT.md](documentation/DEMO_SCRIPT.md)
- **Final Submission Checklist:** [documentation/SUBMISSION_CHECKLIST.md](documentation/SUBMISSION_CHECKLIST.md)
- **Hosted Demo / Pitch Video URL:** *Local reproduction ready (`http://127.0.0.1:5173` / `http://127.0.0.1:8000`); add Vercel/YouTube links after uploading.*

## 8. Team

**Team Hackers** — *Easwari Engineering College (Second Year, B.Tech Information Technology)*  
- **Sathiya Narayanan V S** (Team Leader)
- **Varnika Sri S**
- **Gokul J**
- **Sindhiya Sridharan**
