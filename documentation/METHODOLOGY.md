# NearGuard AI — Surrogate Safety & Simulation Methodology

## 1. Object Detection & Multi-Object Tracking

- **Detector**: Ultralytics `yolov8n` restricted to COCO road-user classes `{0: pedestrian, 1: bicycle, 2: car, 5: bus, 7: truck, 3: motorcycle}`. Inference runs at a low detection floor (`min(0.15, confidence_threshold)`) so two-stage tracking can recover occluded low-confidence detections.
- **Tracker**: Kalman-filtered 8-state bounding-box tracker (`[cx, cy, a, h, vx, vy, va, vh]`) with two-stage Hungarian IoU assignment (`high` detections >= caller threshold first, `low` detections second). Track quality penalizes fragmentation and missing frames; tracks below `min_track_quality` (default `0.35`) trigger `"Insufficient evidence"` risk labels rather than forced severity.

## 2. Planar Homography Calibration

- Converts pixel bottom-center footpoints `(u, v)` to metric road-plane coordinates `(X, Y)` in metres using `cv2.findHomography`.
- Validation checks: minimum 4 point pairs, non-collinearity of image and ground points (triangle area check), finite determinant / condition checks, and mean pixel reprojection error.
- **Uncalibrated Mode**: When no valid homography is attached, NearGuard AI explicitly sets `is_calibrated = false`, suppresses metric speed (`km/h`) and metric distance (`m`) claims, and relies only on image-space pixel proximity or conflict-zone temporal occupancy—classifying uncalibrated proximity without zone PET as `"Insufficient evidence"`.

## 3. Surrogate Conflict Indicators (TTC & PET)

### Time-to-Collision (TTC)
Under a constant-velocity horizon (`prediction_horizon_sec`, default `4.0s`) on calibrated ground positions `p_a, p_b` and velocities `v_a, v_b`:
- Relative position `r = p_b - p_a` and relative velocity `v = v_b - v_a`.
- Converging check requires `dot(r, v) < 0` and `||v|| >= 0.25 m/s`.
- Time to closest approach: `t_closest = -dot(r, v) / dot(v, v)`.
- Minimum predicted separation: `d_min = ||r + v * t_closest||`.
- A conflict is flagged when `0 <= t_closest <= prediction_horizon_sec` and `d_min <= threshold_m` (configured `collision_distance_m` or combined class safety-envelope radii).

### Post-Encroachment Time (PET)
For a user-defined conflict zone polygon:
- Tracks entering/exiting the zone produce `ZoneOccupancy(entry_sec, exit_sec)`.
- If occupancy intervals overlap, `overlapping_occupancy = true` (`PET = 0.0s`).
- Otherwise, `PET = second_entry_sec - first_exit_sec`.

## 4. Transparent Risk Classification

Default research thresholds (`RiskThresholdsConfig`, configurable per job and in the UI):
- `ttc_high_sec = 1.5s`, `ttc_moderate_sec = 3.0s`
- `pet_high_sec = 1.0s`, `pet_moderate_sec = 2.5s`
- `min_track_quality = 0.35`

These thresholds are documented research heuristics (not certified statutory standards). Every event stores a human-readable `explanation`, `quality_flags`, `model_version`, `calibration_version`, and `risk_thresholds`.

## 5. Eclipse SUMO + TraCI Digital Twin

- Generates a 4-leg intersection with dedicated pedestrian sidewalks (`allow="pedestrian"`) and vehicle lanes (`disallow="pedestrian"`), compiled per run via `netconvert`.
- Compares matched-seed runs across:
  1. **Scenario A (`baseline`)**: Unprotected crossing at higher approach speed (default `50 km/h`, `impatience=0.35`).
  2. **Scenario B (`speed_management`)**: Traffic calming / reduced approach speed (default `30 km/h`, `impatience=0.10`).
  3. **Scenario C (`crossing_protection`)**: Signalized center node (`type="traffic_light"`) with reduced crossing speed (`<= 20 km/h`).
- **Scope Caveat**: The Digital Twin models an illustrative synthetic 4-leg intersection. Conflict-rate reductions reflect simulated surrogate conflict proxy counts under matched demand—not calibrated physical crash reductions.
