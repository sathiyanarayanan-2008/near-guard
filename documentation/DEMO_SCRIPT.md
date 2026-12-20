# NearGuard AI — 2-Minute Demonstration Script

**Target Duration:** 1 minute 50 seconds – 2 minutes 00 seconds  
**Setup Before Recording:** Start backend (`uvicorn app.main:app --port 8000`) and frontend (`npm run dev`), open `http://127.0.0.1:5173/` at 1440×900, and keep `sample_data/fixtures/road_interaction_sample.mp4` ready.

---

### [0:00 – 0:20] Hook & Theme (Overview Page)
- **On Screen:** Overview dashboard showing the conceptual 3D intersection banner, KPI cards, and *"Protecting Two-Wheeler Riders & Pedestrians"* badge.
- **Narration:**  
  > "Every day on mixed urban roads, pedestrians and two-wheeler riders face near-miss conflicts long before a fatal crash appears in police records. We are Team Hackers from Easwari Engineering College, and this is **NearGuard AI** — an advisory road safety platform built for the IIT Madras Road Safety Hackathon 2027."

### [0:20 – 0:50] Real Road Vision, Homography & ByteTrack (Road Vision + Object Tracking)
- **On Screen:** Open **Road Vision**, upload `road_interaction_sample.mp4` (`768x432`, `12 FPS`), switch briefly to **Object Tracking** showing 4-point planar homography calibration (`0.00 px RMS`) and the crossing polygon, then trigger **Run Real CV & Near-Miss Analysis**.
- **Narration:**  
  > "We upload authorized road footage and calibrate a 4-point planar homography so pixel footpoints map to real-world metres—never fabricating metric speeds on uncalibrated feeds. Ultralytics YOLOv8n detects pedestrians, cyclists, motorcycles, and vehicles, while our ByteTrack-style Kalman tracker maintains persistent IDs and track-quality scores at ~14 FPS on CPU."

### [0:50 – 1:15] Explainable Near-Miss Detection & Human Review (Near-Miss Analyzer)
- **On Screen:** Scrub annotated keyframes, open **Object Tracking** table (`#1 pedestrian`, `#3 car`, `#6 bicycle`, calibrated `km/h`), then open **Near-Miss Analyzer** and click a `High` conflict event (`TTC = 0.43s`, `0.74m` separation) and click **Confirm Conflict**.
- **Narration:**  
  > "Using constant-velocity Time-to-Collision and zone Post-Encroachment Time, NearGuard AI flags candidate conflicts—like this pedestrian-cyclist convergence at 0.43 seconds TTC—with transparent explanations. Qualified safety reviewers confirm or reject each event with an audited review trail."

### [1:15 – 1:40] Counterfactual Safety Digital Twin & Benchmarks (Safety Digital Twin + Benchmarks)
- **On Screen:** Open **Safety Digital Twin**, show the matched-seed SUMO + TraCI trajectories (`50 km/h` Baseline vs. `30 km/h` Speed Management vs. Signalized Crossing), then show **Benchmarks** (`F1 = 1.0` on trajectory fixtures, `F1 = 0.96` on sample detection frames).
- **Narration:**  
  > "Before changing physical road infrastructure, engineers test interventions inside our Eclipse SUMO and TraCI Digital Twin using matched demand and random seeds—measuring conflict-rate and delay trade-offs honestly, alongside reproducible benchmark metrics."

### [1:40 – 2:00] Evidence Vault, Safety Ethics & Close (Evidence & Reports)
- **On Screen:** Open **Evidence & Reports** (best-effort face blur notice, PDF/CSV/JSON export buttons) and **Safety Hotspots** (verified GPS coordinates only).
- **Narration:**  
  > "Verified hotspots map only explicitly supplied coordinates, and engineers can export audited PDF, CSV, and JSON reports. NearGuard AI is an advisory decision-support prototype—helping cities detect danger before it becomes a disaster. Thank you."
