"""Unit tests for calibration, speed conversion, tracking, TTC, PET, deduplication, risk, and simulation rates."""

import math
import pytest

from app.schemas import RiskThresholdsConfig
from app.services.calibration.homography import (
    compute_homography_calibration,
    convert_mps_to_kmh,
    pixel_to_ground,
)
from app.services.conflicts.near_miss import (
    FrameConflictSample,
    ZoneOccupancy,
    classify_interaction_pair,
    compute_ttc,
    compute_zone_pet,
    deduplicate_conflict_samples,
)
from app.services.risk.classifier import classify_conflict_risk, compute_exposure_normalized_rate
from app.services.simulation.sumo_runner import compute_simulated_reduction_pct
from app.services.tracking.bytetrack import ByteTracker
from app.services.vision.detector import Detection


def test_homography_validation_and_mapping():
    # Planar rectangle: pixels (0,0)->(0,0), (400,0)->(10,0), (400,200)->(10,5), (0,200)->(0,5)
    img_pts = [[100.0, 100.0], [500.0, 100.0], [500.0, 300.0], [100.0, 300.0]]
    gnd_pts = [[0.0, 0.0], [10.0, 0.0], [10.0, 5.0], [0.0, 5.0]]
    res = compute_homography_calibration(img_pts, gnd_pts)
    assert res.is_valid is True
    assert res.homography_matrix is not None
    assert res.reprojection_error_px is not None
    assert res.reprojection_error_px < 1.0

    mapped = pixel_to_ground(res.homography_matrix, 300.0, 200.0)
    assert mapped is not None
    assert math.isclose(mapped[0], 5.0, abs_tol=0.05)
    assert math.isclose(mapped[1], 2.5, abs_tol=0.05)


def test_homography_rejects_collinear_and_insufficient_points():
    too_few = compute_homography_calibration([[0, 0], [10, 0], [10, 10]], [[0, 0], [1, 0], [1, 1]])
    assert too_few.is_valid is False

    collinear = compute_homography_calibration(
        [[0.0, 0.0], [100.0, 0.0], [200.0, 0.0], [300.0, 0.0]],
        [[0.0, 0.0], [2.0, 0.0], [4.0, 0.0], [6.0, 0.0]],
    )
    assert collinear.is_valid is False


def test_speed_conversion_exact_factor():
    assert math.isclose(convert_mps_to_kmh(10.0), 36.0, rel_tol=1e-6)
    assert math.isclose(convert_mps_to_kmh(13.8888889), 50.0, abs_tol=0.01)


def test_ttc_crossing_and_approaching_trajectories():
    # Pedestrian moving +x at 1.2 m/s, motorcycle moving +y at 6.0 m/s -> converge near (2.4, 2.0) at t=2.0s
    ttc, min_sep, _ = compute_ttc(
        pos_a=(0.0, 2.0),
        vel_a=(1.2, 0.0),
        pos_b=(2.4, -10.0),
        vel_b=(0.0, 6.0),
        class_a="pedestrian",
        class_b="motorcycle",
        prediction_horizon_sec=4.0,
        collision_distance_m=2.0,
    )
    assert ttc is not None
    assert math.isclose(ttc, 2.0, abs_tol=0.15)
    assert min_sep is not None and min_sep < 0.5


def test_ttc_rejects_separating_parallel_stationary_and_non_overlapping():
    # Separating
    ttc_sep, _, _ = compute_ttc((0.0, 0.0), (-2.0, 0.0), (5.0, 0.0), (5.0, 0.0), "pedestrian", "car")
    assert ttc_sep is None

    # Parallel matched speed
    ttc_par, _, _ = compute_ttc((0.0, 0.0), (8.0, 0.0), (0.0, 4.0), (8.0, 0.0), "motorcycle", "car")
    assert ttc_par is None

    # Stationary
    ttc_stat, _, _ = compute_ttc((0.0, 0.0), (0.0, 0.0), (1.0, 0.0), (0.0, 0.0), "pedestrian", "car")
    assert ttc_stat is None

    # Converging in time, but lateral clearance is 5m (> 2m safety envelope) -> NOT TTC!
    ttc_miss, min_sep, _ = compute_ttc(
        pos_a=(0.0, 0.0),
        vel_a=(0.0, 0.0),
        pos_b=(-10.0, 5.0),
        vel_b=(5.0, 0.0),
        class_a="pedestrian",
        class_b="car",
        prediction_horizon_sec=4.0,
        collision_distance_m=2.0,
    )
    assert ttc_miss is None
    assert min_sep is not None and math.isclose(min_sep, 5.0, abs_tol=0.05)


def test_pet_and_overlapping_occupancy():
    occ_a = ZoneOccupancy(track_id=1, class_name="pedestrian", entry_sec=1.0, exit_sec=2.5, entry_frame=25, exit_frame=62)
    occ_b = ZoneOccupancy(track_id=2, class_name="motorcycle", entry_sec=3.3, exit_sec=4.1, entry_frame=82, exit_frame=102)
    pet = compute_zone_pet(occ_a, occ_b)
    assert pet is not None
    assert pet.overlapping_occupancy is False
    assert pet.pet_sec is not None and math.isclose(pet.pet_sec, 0.8, abs_tol=1e-6)

    # Overlapping occupancy must NOT be reported as positive PET
    occ_overlap = ZoneOccupancy(track_id=3, class_name="car", entry_sec=2.0, exit_sec=3.5, entry_frame=50, exit_frame=88)
    pet_ov = compute_zone_pet(occ_a, occ_overlap)
    assert pet_ov is not None
    assert pet_ov.overlapping_occupancy is True
    assert pet_ov.pet_sec is None


def test_conflict_deduplication_and_risk_classification():
    samples = [
        FrameConflictSample(
            frame_index=i,
            timestamp_sec=i * 0.2,
            track_a_id=1,
            track_b_id=2,
            class_a="pedestrian",
            class_b="motorcycle",
            interaction_category="motorcycle_pedestrian",
            ttc_sec=1.8 - (i * 0.2),
            pet_sec=None,
            overlapping_occupancy=False,
            distance_m=3.0 - (i * 0.4),
            distance_px=60.0,
            max_speed_kmh=32.0,
            is_calibrated=True,
            quality_a=0.85,
            quality_b=0.88,
            occlusion_flag=False,
            center_image_x=320.0,
            center_image_y=240.0,
        )
        for i in range(1, 5)
    ]
    dedup = deduplicate_conflict_samples(samples, merge_gap_sec=1.5)
    assert len(dedup) == 1
    assert math.isclose(dedup[0].ttc_min_sec or 99.0, 1.0, abs_tol=1e-5)

    thresholds = RiskThresholdsConfig()
    assessment = classify_conflict_risk(dedup[0], thresholds)
    assert assessment.risk_level == "High"
    assert "pedestrian" in assessment.explanation.lower()
    assert "motorcycle" in assessment.explanation.lower()

    # Low track quality -> Insufficient evidence
    dedup[0].min_track_quality = 0.1
    low_q = classify_conflict_risk(dedup[0], thresholds)
    assert low_q.risk_level == "Insufficient evidence"

    # Uncalibrated without PET -> Insufficient evidence (approximate visual proximity only)
    dedup[0].min_track_quality = 0.85
    dedup[0].is_calibrated = False
    dedup[0].ttc_min_sec = None
    uncal = classify_conflict_risk(dedup[0], thresholds)
    assert uncal.risk_level == "Insufficient evidence"


def test_bytetrack_persistence_through_brief_occlusion():
    tracker = ByteTracker(high_thresh=0.45, low_thresh=0.15, max_time_lost=5)
    det_ped = Detection(bbox=(100, 100, 140, 200), confidence=0.85, class_id=0, class_name="pedestrian", raw_coco_name="person")
    t0 = tracker.update([det_ped], frame_index=0, timestamp_sec=0.0)
    assert len(t0) == 1
    tid = t0[0].track_id

    # Frame 1: slight move, high conf
    det_ped_1 = Detection(bbox=(104, 100, 144, 200), confidence=0.82, class_id=0, class_name="pedestrian", raw_coco_name="person")
    t1 = tracker.update([det_ped_1], frame_index=1, timestamp_sec=0.04)
    assert t1[0].track_id == tid

    # Frame 2: brief occlusion (no detection)
    t2 = tracker.update([], frame_index=2, timestamp_sec=0.08)
    assert len(t2) == 0

    # Frame 3: reappears with low confidence (ByteTrack stage 2 recovery!)
    det_ped_3 = Detection(bbox=(112, 100, 152, 200), confidence=0.22, class_id=0, class_name="pedestrian", raw_coco_name="person")
    t3 = tracker.update([det_ped_3], frame_index=3, timestamp_sec=0.12)
    assert len(t3) == 1
    assert t3[0].track_id == tid


def test_exposure_rate_and_simulation_reduction():
    assert compute_exposure_normalized_rate(2, 0) is None
    assert compute_exposure_normalized_rate(3, 150) == 20.0

    assert compute_simulated_reduction_pct(0.0, 10.0) is None
    assert compute_simulated_reduction_pct(None, 10.0) is None
    assert compute_simulated_reduction_pct(50.0, 35.0) == 30.0
    # Negative reduction represents an increase
    assert compute_simulated_reduction_pct(40.0, 50.0) == -25.0
    assert classify_interaction_pair("car", "car") is None
    assert classify_interaction_pair("motorcycle", "pedestrian") == "motorcycle_pedestrian"
