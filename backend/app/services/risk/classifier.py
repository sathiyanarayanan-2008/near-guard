"""Transparent, configurable heuristic risk engine with explainable classifications."""

from dataclasses import dataclass
from typing import Any, Optional

from app.schemas import RiskThresholdsConfig
from app.services.conflicts.near_miss import DeduplicatedConflict
from app.services.vision.detector import VULNERABLE_ROAD_USERS


@dataclass
class RiskAssessment:
    risk_level: str  # Low | Moderate | High | Insufficient evidence
    risk_score: float  # 0..100 heuristic index (research assumption)
    explanation: str
    quality_flags: dict[str, Any]


def classify_conflict_risk(
    conflict: DeduplicatedConflict,
    thresholds: RiskThresholdsConfig,
    zone_name: str = "Primary Intersection Zone",
) -> RiskAssessment:
    """
    Classify near-miss severity transparently from TTC, PET, vulnerability, and track/calibration quality.

    Thresholds are documented research assumptions and are never claimed as universal road standards.
    """
    quality_flags = {
        "calibrated_ground_plane": conflict.is_calibrated,
        "min_track_quality": round(conflict.min_track_quality, 3),
        "occlusion_detected": conflict.occlusion_flag,
        "overlapping_zone_occupancy": conflict.overlapping_occupancy,
        "ttc_available": conflict.ttc_min_sec is not None,
        "pet_available": conflict.pet_sec is not None,
    }

    # Insufficient evidence if track quality is below threshold or uncalibrated without zone PET
    if conflict.min_track_quality < thresholds.min_track_quality:
        return RiskAssessment(
            risk_level="Insufficient evidence",
            risk_score=15.0,
            explanation=(
                f"Insufficient evidence for {conflict.class_a} (track #{conflict.track_a_id}) and "
                f"{conflict.class_b} (track #{conflict.track_b_id}) in {zone_name}: minimum track quality "
                f"({conflict.min_track_quality:.2f}) is below configured threshold ({thresholds.min_track_quality:.2f})."
            ),
            quality_flags=quality_flags,
        )

    if not conflict.is_calibrated and conflict.pet_sec is None and not conflict.overlapping_occupancy:
        return RiskAssessment(
            risk_level="Insufficient evidence",
            risk_score=25.0,
            explanation=(
                f"Approximate visual proximity only ({conflict.min_distance_px:.0f} px) between "
                f"{conflict.class_a} (track #{conflict.track_a_id}) and {conflict.class_b} (track #{conflict.track_b_id}) "
                f"in {zone_name}. Camera is uncalibrated, so metric speed, distance, and TTC cannot be verified."
            ),
            quality_flags=quality_flags,
        )

    vru_involved = (conflict.class_a in VULNERABLE_ROAD_USERS) or (conflict.class_b in VULNERABLE_ROAD_USERS)
    pedestrian_involved = "pedestrian" in (conflict.class_a, conflict.class_b)

    score = 20.0
    evidence_parts: list[str] = []
    severity_rank = 0  # 0=Low, 1=Moderate, 2=High

    if conflict.ttc_min_sec is not None:
        evidence_parts.append(f"minimum estimated TTC of {conflict.ttc_min_sec:.2f}s")
        if conflict.ttc_min_sec <= thresholds.ttc_high_sec:
            severity_rank = max(severity_rank, 2)
            score += 45.0
        elif conflict.ttc_min_sec <= thresholds.ttc_moderate_sec:
            severity_rank = max(severity_rank, 1)
            score += 28.0
        else:
            score += 10.0

    if conflict.overlapping_occupancy:
        evidence_parts.append("overlapping conflict-zone occupancy")
        severity_rank = max(severity_rank, 2 if vru_involved else 1)
        score += 35.0
    elif conflict.pet_sec is not None:
        evidence_parts.append(f"observed conflict-zone PET of {conflict.pet_sec:.2f}s")
        if conflict.pet_sec <= thresholds.pet_high_sec:
            severity_rank = max(severity_rank, 2)
            score += 40.0
        elif conflict.pet_sec <= thresholds.pet_moderate_sec:
            severity_rank = max(severity_rank, 1)
            score += 22.0
        else:
            score += 8.0

    if conflict.min_distance_m is not None:
        evidence_parts.append(f"minimum ground separation of {conflict.min_distance_m:.2f}m")
        if conflict.min_distance_m <= 1.2:
            score += 15.0

    if pedestrian_involved:
        score += 12.0
    elif vru_involved:
        score += 8.0

    if conflict.occlusion_flag:
        score -= 5.0
        evidence_parts.append("partial occlusion noted")

    score = max(0.0, min(100.0, round(score, 1)))
    level = {0: "Low", 1: "Moderate", 2: "High"}[severity_rank]

    # Escalate Moderate to High only when pedestrian is involved with tight metric evidence and high score
    if level == "Moderate" and pedestrian_involved and score >= 75.0 and conflict.is_calibrated:
        level = "High"

    evidence_text = "; ".join(evidence_parts) if evidence_parts else "observed trajectory proximity"
    calib_note = "calibrated ground-plane tracking" if conflict.is_calibrated else "temporal zone occupancy (uncalibrated view)"

    explanation = (
        f"Potential {level.lower()}-risk interaction: {conflict.class_a} (track #{conflict.track_a_id}) and "
        f"{conflict.class_b} (track #{conflict.track_b_id}) converge in {zone_name} based on {evidence_text}. "
        f"Classification derived from {calib_note} (track quality {conflict.min_track_quality:.2f}) "
        f"using configurable research-assumption thresholds."
    )

    return RiskAssessment(
        risk_level=level,
        risk_score=score,
        explanation=explanation,
        quality_flags=quality_flags,
    )


def compute_exposure_normalized_rate(confirmed_severe_conflicts: int, relevant_interactions: int) -> Optional[float]:
    """
    Severe conflict rate = 1000 * confirmed severe conflicts / relevant crossing interactions.
    Returns None when denominator is zero (displayed as 'Insufficient data').
    """
    if relevant_interactions <= 0:
        return None
    return round((1000.0 * confirmed_severe_conflicts) / relevant_interactions, 2)


def run_threshold_sensitivity_analysis(
    conflicts: list[DeduplicatedConflict],
    base_thresholds: RiskThresholdsConfig,
) -> list[dict[str, Any]]:
    """Evaluate how Moderate/High counts change across +/-20% threshold variations."""
    variants = [
        ("Strict (-20% TTC/PET)", 0.8),
        ("Baseline (Configured)", 1.0),
        ("Lenient (+20% TTC/PET)", 1.2),
    ]
    summary = []
    for label, scale in variants:
        varied = RiskThresholdsConfig(
            ttc_high_sec=round(base_thresholds.ttc_high_sec * scale, 2),
            ttc_moderate_sec=round(base_thresholds.ttc_moderate_sec * scale, 2),
            pet_high_sec=round(base_thresholds.pet_high_sec * scale, 2),
            pet_moderate_sec=round(base_thresholds.pet_moderate_sec * scale, 2),
            prediction_horizon_sec=base_thresholds.prediction_horizon_sec,
            collision_distance_m=base_thresholds.collision_distance_m,
            uncalibrated_distance_px=base_thresholds.uncalibrated_distance_px,
            min_track_quality=base_thresholds.min_track_quality,
        )
        counts = {"High": 0, "Moderate": 0, "Low": 0, "Insufficient evidence": 0}
        for c in conflicts:
            res = classify_conflict_risk(c, varied)
            counts[res.risk_level] += 1
        summary.append(
            {
                "variant": label,
                "ttc_high_sec": varied.ttc_high_sec,
                "pet_high_sec": varied.pet_high_sec,
                "counts": counts,
            }
        )
    return summary
