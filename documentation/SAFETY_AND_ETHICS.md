# NearGuard AI — Safety, Privacy & Responsible AI Notice

## 1. Advisory Research Prototype Only

NearGuard AI is a road safety analytics and simulation prototype developed for academic/hackathon research.
- It is **not** a certified collision-avoidance system, law-enforcement enforcement tool, or automated traffic-signal controller.
- All risk classifications (`High`, `Moderate`, `Low`, `Insufficient evidence`) and site recommendations are advisory decision-support outputs intended for review by qualified road safety engineers.

## 2. Strict Non-Fabrication & Honesty Guarantees

- **No Fake Detections or Metrics**: If `yolov8n.pt` weights or Eclipse SUMO binaries are absent, `/api/system/dependencies` and execution endpoints explicitly report unavailability and setup instructions instead of returning synthetic detections or simulated scores.
- **Uncalibrated Honesty**: Uncalibrated camera feeds never report fabricated `km/h` speeds or metric TTC distances.
- **Map Coordinates**: `SafetyHotspotsPage` plots geographic pins **only** for `road_sites` that have verified coordinates (`coordinates_verified=True`). Unverified sites are never placed at guessed map coordinates.
- **Synthetic vs. Field Labelling**: Benchmark and simulation outputs clearly distinguish deterministic synthetic fixtures and illustrative SUMO intersections from held-out field footage.

## 3. Privacy & Visual Redaction Scope

- When generating PDF evidence reports (`redacted_faces_plates=true`), NearGuard AI applies OpenCV Haar-cascade frontal-face detection and Gaussian blur to exported conflict keyframe snapshots.
- **Explicit Limitation**: Automatic license-plate detection is **not** currently enabled in this prototype, and non-frontal/distant faces may not be caught by Haar cascades. Complete anonymization is never claimed; operators must review exported media before sharing externally.

## 4. Access Control & Deployment Security

- `LOCAL_DEMO_MODE=true` enables frictionless local demonstration on `localhost`.
- For shared or network deployments, set `LOCAL_DEMO_MODE=false`, configure a strong `SECRET_KEY`, restrict `CORS_ORIGINS`, and authenticate reviewer mutations via `/api/auth/login` (bcrypt password hashing + HS256 JWT bearer tokens).
- Video uploads validate extensions (`.mp4`, `.avi`, `.mov`), file magic bytes, size limits (`UPLOAD_MAX_MB`), and OpenCV frame decodeability before storage.
