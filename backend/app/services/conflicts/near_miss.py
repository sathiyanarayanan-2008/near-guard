"""Mathematically grounded near-miss detection engine (TTC, PET, deduplication)."""

from dataclasses import dataclass, field
from typing import Optional

import cv2
import numpy as np

from app.schemas import RiskThresholdsConfig

# Approximate physical half-width / safety envelope radii in metres for ground-plane overlap check.
CLASS_ENVELOPE_RADIUS_M: dict[str, float] = {
    "pedestrian": 0.45,
    "bicycle": 0.70,
    "motorcycle": 0.85,
    "car": 1.35,
    "bus": 1.85,
    "truck": 1.85,
}


def classify_interaction_pair(class_a: str, class_b: str) -> Optional[str]:
    """Return target interaction category or None if pair is outside safety scope."""
    pair = {class_a, class_b}
    heavy_or_car = {"car", "bus", "truck"}
    if "pedestrian" in pair:
        if "motorcycle" in pair:
            return "motorcycle_pedestrian"
        if pair & heavy_or_car:
            return "vehicle_pedestrian"
        if "bicycle" in pair:
            return "cyclist_pedestrian"
        return None
    if "motorcycle" in pair:
        if pair & heavy_or_car or (class_a == "motorcycle" and class_b == "motorcycle"):
            return "motorcycle_vehicle"
        if "bicycle" in pair:
            return "motorcycle_vehicle"
        return None
    if "bicycle" in pair and (pair & heavy_or_car):
        return "cyclist_vehicle"
    return None


def compute_ttc(
    pos_a: tuple[float, float],
    vel_a: tuple[float, float],
    pos_b: tuple[float, float],
    vel_b: tuple[float, float],
    class_a: str,
    class_b: str,
    prediction_horizon_sec: float = 4.0,
    collision_distance_m: Optional[float] = None,
    min_rel_speed_mps: float = 0.25,
) -> tuple[Optional[float], Optional[float], str]:
    """
    Compute Time-to-Collision (TTC) under constant-velocity horizon if safety envelopes overlap.

    Returns (ttc_sec, predicted_min_distance_m, reason).
    """
    pa = np.asarray(pos_a, dtype=np.float64)
    pb = np.asarray(pos_b, dtype=np.float64)
    va = np.asarray(vel_a, dtype=np.float64)
    vb = np.asarray(vel_b, dtype=np.float64)

    speed_a = float(np.linalg.norm(va))
    speed_b = float(np.linalg.norm(vb))
    if speed_a < 0.15 and speed_b < 0.15:
        return (None, None, "Both road users are effectively stationary.")

    r = pb - pa
    v = vb - va
    v_sq = float(np.dot(v, v))
    if v_sq < (min_rel_speed_mps ** 2):
        return (None, None, "Relative velocity is near zero (parallel or matched motion).")

    r_dot_v = float(np.dot(r, v))
    if r_dot_v >= 0.0:
        return (None, None, "Road users are separating or not on a converging path.")

    t_closest = -r_dot_v / v_sq
    if t_closest < 0.0:
        return (None, None, "Closest approach occurred in the past.")
    if t_closest > prediction_horizon_sec:
        return (None, None, f"Closest approach ({t_closest:.2f}s) exceeds prediction horizon ({prediction_horizon_sec:.2f}s).")

    min_sep = float(np.linalg.norm(r + v * t_closest))
    envelope_m = (
        float(collision_distance_m)
        if collision_distance_m is not None
        else CLASS_ENVELOPE_RADIUS_M.get(class_a, 1.0) + CLASS_ENVELOPE_RADIUS_M.get(class_b, 1.0)
    )
    # Use the smaller of user collision_distance_m and physical envelope * 1.15 if reasonable,
    # or explicitly check against configured collision_distance_m
    threshold_m = max(envelope_m, 0.5) if collision_distance_m is None else float(collision_distance_m)
    if min_sep > threshold_m:
        return (
            None,
            min_sep,
            f"Trajectories pass with {min_sep:.2f}m clearance (> {threshold_m:.2f}m safety envelope); not a collision course.",
        )

    return (float(t_closest), min_sep, "Predicted safety-envelope overlap within prediction horizon.")


def point_in_polygon(pt: tuple[float, float], polygon: list[list[float]]) -> bool:
    """Return True if point lies inside or on the boundary of polygon."""
    if len(polygon) < 3:
        return False
    contour = np.asarray(polygon, dtype=np.float32).reshape((-1, 1, 2))
    res = cv2.pointPolygonTest(contour, (float(pt[0]), float(pt[1])), False)
    return res >= 0


@dataclass
class ZoneOccupancy:
    track_id: int
    class_name: str
    entry_sec: float
    exit_sec: float
    entry_frame: int
    exit_frame: int


@dataclass
class PetResult:
    pet_sec: Optional[float]
    overlapping_occupancy: bool
    conflict_frame: int
    timestamp_sec: float
    reason: str


def compute_zone_pet(
    occ_a: ZoneOccupancy,
    occ_b: ZoneOccupancy,
    max_pet_window_sec: float = 5.0,
) -> Optional[PetResult]:
    """
    Calculate Post-Encroachment Time (PET) for two road users occupying the same conflict zone.

    Overlapping occupancy is flagged separately rather than reported as positive PET.
    """
    latest_entry = max(occ_a.entry_sec, occ_b.entry_sec)
    earliest_exit = min(occ_a.exit_sec, occ_b.exit_sec)

    if latest_entry <= earliest_exit:
        mid_frame = int((max(occ_a.entry_frame, occ_b.entry_frame) + min(occ_a.exit_frame, occ_b.exit_frame)) / 2)
        return PetResult(
            pet_sec=None,
            overlapping_occupancy=True,
            conflict_frame=mid_frame,
            timestamp_sec=latest_entry,
            reason="Simultaneous/overlapping occupancy inside conflict zone.",
        )

    if occ_a.exit_sec < occ_b.entry_sec:
        pet = occ_b.entry_sec - occ_a.exit_sec
        conflict_frame = occ_b.entry_frame
        ts = occ_b.entry_sec
    else:
        pet = occ_a.entry_sec - occ_b.exit_sec
        conflict_frame = occ_a.entry_frame
        ts = occ_a.entry_sec

    if pet > max_pet_window_sec:
        return None

    return PetResult(
        pet_sec=float(pet),
        overlapping_occupancy=False,
        conflict_frame=conflict_frame,
        timestamp_sec=ts,
        reason=f"Observed conflict-zone PET of {pet:.2f}s.",
    )


@dataclass
class FrameConflictSample:
    frame_index: int
    timestamp_sec: float
    track_a_id: int
    track_b_id: int
    class_a: str
    class_b: str
    interaction_category: str
    ttc_sec: Optional[float]
    pet_sec: Optional[float]
    overlapping_occupancy: bool
    distance_m: Optional[float]
    distance_px: float
    max_speed_kmh: Optional[float]
    is_calibrated: bool
    quality_a: float
    quality_b: float
    occlusion_flag: bool
    center_image_x: float
    center_image_y: float


@dataclass
class DeduplicatedConflict:
    track_a_id: int
    track_b_id: int
    class_a: str
    class_b: str
    interaction_category: str
    start_sec: float
    end_sec: float
    timestamp_sec: float
    evidence_frame_index: int
    ttc_min_sec: Optional[float]
    pet_sec: Optional[float]
    overlapping_occupancy: bool
    min_distance_m: Optional[float]
    min_distance_px: Optional[float]
    max_speed_kmh: Optional[float]
    is_calibrated: bool
    min_track_quality: float
    occlusion_flag: bool
    center_image_x: float
    center_image_y: float
    sample_count: int = 1


def deduplicate_conflict_samples(
    samples: list[FrameConflictSample],
    merge_gap_sec: float = 1.5,
) -> list[DeduplicatedConflict]:
    """Merge consecutive frame-level samples for the same track pair into distinct events."""
    if not samples:
        return []

    by_pair: dict[tuple[int, int], list[FrameConflictSample]] = {}
    for s in samples:
        key = (min(s.track_a_id, s.track_b_id), max(s.track_a_id, s.track_b_id))
        by_pair.setdefault(key, []).append(s)

    events: list[DeduplicatedConflict] = []
    for pair_key, group in by_pair.items():
        group.sort(key=lambda x: x.timestamp_sec)
        clusters: list[list[FrameConflictSample]] = []
        current_cluster: list[FrameConflictSample] = [group[0]]
        for item in group[1:]:
            if item.timestamp_sec - current_cluster[-1].timestamp_sec <= merge_gap_sec:
                current_cluster.append(item)
            else:
                clusters.append(current_cluster)
                current_cluster = [item]
        clusters.append(current_cluster)

        for cluster in clusters:
            # Pick representative peak frame: minimum TTC if available, else minimum distance
            def _severity_key(x: FrameConflictSample) -> tuple[int, float, float]:
                has_ttc = 0 if x.ttc_sec is not None else 1
                ttc_val = x.ttc_sec if x.ttc_sec is not None else 999.0
                dist_val = x.distance_m if x.distance_m is not None else x.distance_px
                return (has_ttc, ttc_val, dist_val)

            peak = min(cluster, key=_severity_key)
            ttcs = [s.ttc_sec for s in cluster if s.ttc_sec is not None]
            pets = [s.pet_sec for s in cluster if s.pet_sec is not None]
            dists_m = [s.distance_m for s in cluster if s.distance_m is not None]
            dists_px = [s.distance_px for s in cluster]
            speeds = [s.max_speed_kmh for s in cluster if s.max_speed_kmh is not None]

            events.append(
                DeduplicatedConflict(
                    track_a_id=peak.track_a_id,
                    track_b_id=peak.track_b_id,
                    class_a=peak.class_a,
                    class_b=peak.class_b,
                    interaction_category=peak.interaction_category,
                    start_sec=cluster[0].timestamp_sec,
                    end_sec=cluster[-1].timestamp_sec,
                    timestamp_sec=peak.timestamp_sec,
                    evidence_frame_index=peak.frame_index,
                    ttc_min_sec=min(ttcs) if ttcs else None,
                    pet_sec=min(pets) if pets else None,
                    overlapping_occupancy=any(s.overlapping_occupancy for s in cluster),
                    min_distance_m=min(dists_m) if dists_m else None,
                    min_distance_px=min(dists_px) if dists_px else None,
                    max_speed_kmh=max(speeds) if speeds else None,
                    is_calibrated=peak.is_calibrated,
                    min_track_quality=min(min(s.quality_a, s.quality_b) for s in cluster),
                    occlusion_flag=any(s.occlusion_flag for s in cluster),
                    center_image_x=peak.center_image_x,
                    center_image_y=peak.center_image_y,
                    sample_count=len(cluster),
                )
            )

    events.sort(key=lambda e: e.timestamp_sec)
    return events


def extract_zone_occupancies(
    track_histories: dict[int, tuple[str, list[dict]]],
    zone_polygon: list[list[float]],
    use_ground_coords: bool,
) -> list[ZoneOccupancy]:
    """Compute contiguous occupancy intervals inside the configured conflict-zone polygon."""
    occupancies: list[ZoneOccupancy] = []
    for tid, (cls_name, pts) in track_histories.items():
        in_zone = False
        entry_sec = 0.0
        entry_frame = 0
        last_sec = 0.0
        last_frame = 0

        for pt in pts:
            coord = pt.get("ground") if use_ground_coords else pt.get("image")
            inside = coord is not None and point_in_polygon(coord, zone_polygon)
            if inside and not in_zone:
                in_zone = True
                entry_sec = pt["timestamp_sec"]
                entry_frame = pt["frame_index"]
                last_sec = entry_sec
                last_frame = entry_frame
            elif inside and in_zone:
                last_sec = pt["timestamp_sec"]
                last_frame = pt["frame_index"]
            elif not inside and in_zone:
                occupancies.append(
                    ZoneOccupancy(
                        track_id=tid,
                        class_name=cls_name,
                        entry_sec=entry_sec,
                        exit_sec=last_sec,
                        entry_frame=entry_frame,
                        exit_frame=last_frame,
                    )
                )
                in_zone = False
        if in_zone:
            occupancies.append(
                ZoneOccupancy(
                    track_id=tid,
                    class_name=cls_name,
                    entry_sec=entry_sec,
                    exit_sec=last_sec,
                    entry_frame=entry_frame,
                    exit_frame=last_frame,
                )
            )
    return occupancies


def evaluate_track_pair_horizon(
    thresholds: RiskThresholdsConfig,
    obs_a: dict,
    obs_b: dict,
    class_a: str,
    class_b: str,
    quality_a: float,
    quality_b: float,
    occlusion_flag: bool,
    is_calibrated: bool,
) -> Optional[FrameConflictSample]:
    """Evaluate a synchronized pair of track observations at one frame."""
    category = classify_interaction_pair(class_a, class_b)
    if category is None:
        return None

    ax, ay = obs_a["bottom_center"]
    bx, by = obs_b["bottom_center"]
    dist_px = float(np.hypot(bx - ax, by - ay))
    mid_x = float((ax + bx) * 0.5)
    mid_y = float((ay + by) * 0.5)

    if is_calibrated and obs_a.get("ground") is not None and obs_b.get("ground") is not None:
        ga = obs_a["ground"]
        gb = obs_b["ground"]
        dist_m = float(np.hypot(gb[0] - ga[0], gb[1] - ga[1]))

        ttc_sec: Optional[float] = None
        if (
            quality_a >= thresholds.min_track_quality
            and quality_b >= thresholds.min_track_quality
            and obs_a.get("velocity") is not None
            and obs_b.get("velocity") is not None
        ):
            ttc_sec, _, _ = compute_ttc(
                pos_a=ga,
                vel_a=obs_a["velocity"],
                pos_b=gb,
                vel_b=obs_b["velocity"],
                class_a=class_a,
                class_b=class_b,
                prediction_horizon_sec=thresholds.prediction_horizon_sec,
                collision_distance_m=thresholds.collision_distance_m,
            )

        speeds = [s for s in (obs_a.get("speed_kmh"), obs_b.get("speed_kmh")) if s is not None]
        max_spd = max(speeds) if speeds else None

        if ttc_sec is not None or dist_m <= thresholds.collision_distance_m:
            return FrameConflictSample(
                frame_index=obs_a["frame_index"],
                timestamp_sec=obs_a["timestamp_sec"],
                track_a_id=obs_a["track_id"],
                track_b_id=obs_b["track_id"],
                class_a=class_a,
                class_b=class_b,
                interaction_category=category,
                ttc_sec=ttc_sec,
                pet_sec=None,
                overlapping_occupancy=False,
                distance_m=dist_m,
                distance_px=dist_px,
                max_speed_kmh=max_spd,
                is_calibrated=True,
                quality_a=quality_a,
                quality_b=quality_b,
                occlusion_flag=occlusion_flag,
                center_image_x=mid_x,
                center_image_y=mid_y,
            )
        return None

    # Uncalibrated visual approximation: image-space proximity only; never report metric TTC/speed.
    if dist_px <= thresholds.uncalibrated_distance_px:
        return FrameConflictSample(
            frame_index=obs_a["frame_index"],
            timestamp_sec=obs_a["timestamp_sec"],
            track_a_id=obs_a["track_id"],
            track_b_id=obs_b["track_id"],
            class_a=class_a,
            class_b=class_b,
            interaction_category=category,
            ttc_sec=None,
            pet_sec=None,
            overlapping_occupancy=False,
            distance_m=None,
            distance_px=dist_px,
            max_speed_kmh=None,
            is_calibrated=False,
            quality_a=quality_a,
            quality_b=quality_b,
            occlusion_flag=occlusion_flag,
            center_image_x=mid_x,
            center_image_y=mid_y,
        )
    return None
