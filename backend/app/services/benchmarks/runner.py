"""Reproducible safety benchmarking suite (detection, near-miss F1, performance, SUMO)."""

import json
from pathlib import Path
import platform
import time
from typing import Any, Optional

import cv2
import psutil

from app.core.config import ROOT_DIR
from app.schemas import RiskThresholdsConfig
from app.services.conflicts.near_miss import (
    FrameConflictSample,
    compute_ttc,
    compute_zone_pet,
    deduplicate_conflict_samples,
    ZoneOccupancy,
)
from app.services.risk.classifier import classify_conflict_risk
from app.services.vision.detector import RoadObjectDetector


def get_hardware_info() -> dict[str, Any]:
    return {
        "platform": platform.platform(),
        "processor": platform.processor() or platform.machine(),
        "python_version": platform.python_version(),
        "cpu_count_logical": psutil.cpu_count(logical=True),
        "ram_gb": round(psutil.virtual_memory().total / (1024 ** 3), 2),
    }


def run_near_miss_fixture_benchmark() -> dict[str, Any]:
    """
    Evaluate deterministic labelled near-miss trajectory fixtures (TP, FP, FN, Precision, Recall, F1).
    Clearly labelled as deterministic mathematical test fixtures.
    """
    fixtures = [
        {
            "name": "ped_moto_crossing_conflict",
            "expected_conflict": True,
            "pos_a": (0.0, 2.0),
            "vel_a": (1.2, 0.0),
            "pos_b": (1.8, -8.0),
            "vel_b": (0.0, 6.5),
            "class_a": "pedestrian",
            "class_b": "motorcycle",
        },
        {
            "name": "car_ped_braking_horizon_conflict",
            "expected_conflict": True,
            "pos_a": (5.0, 0.0),
            "vel_a": (0.0, 1.3),
            "pos_b": (-9.0, 2.0),
            "vel_b": (9.0, 0.0),
            "class_a": "pedestrian",
            "class_b": "car",
        },
        {
            "name": "moto_car_converging_merge",
            "expected_conflict": True,
            "pos_a": (0.0, 0.0),
            "vel_a": (8.0, 0.5),
            "pos_b": (10.0, -4.0),
            "vel_b": (1.0, 3.2),
            "class_a": "motorcycle",
            "class_b": "car",
        },
        {
            "name": "separating_after_crossing",
            "expected_conflict": False,
            "pos_a": (0.0, 0.0),
            "vel_a": (-1.5, 0.0),
            "pos_b": (4.0, 0.0),
            "vel_b": (8.0, 0.0),
            "class_a": "pedestrian",
            "class_b": "car",
        },
        {
            "name": "parallel_safe_lanes",
            "expected_conflict": False,
            "pos_a": (0.0, 0.0),
            "vel_a": (8.0, 0.0),
            "pos_b": (0.0, 4.5),
            "vel_b": (8.2, 0.0),
            "class_a": "motorcycle",
            "class_b": "car",
        },
        {
            "name": "stationary_pedestrian_and_parked_car",
            "expected_conflict": False,
            "pos_a": (0.0, 0.0),
            "vel_a": (0.0, 0.0),
            "pos_b": (1.2, 0.0),
            "vel_b": (0.0, 0.0),
            "class_a": "pedestrian",
            "class_b": "car",
        },
    ]

    thresholds = RiskThresholdsConfig()
    tp = fp = fn = tn = 0
    details = []
    for fx in fixtures:
        ttc, min_sep, reason = compute_ttc(
            pos_a=fx["pos_a"],
            vel_a=fx["vel_a"],
            pos_b=fx["pos_b"],
            vel_b=fx["vel_b"],
            class_a=fx["class_a"],
            class_b=fx["class_b"],
            prediction_horizon_sec=thresholds.prediction_horizon_sec,
            collision_distance_m=thresholds.collision_distance_m,
        )
        predicted_conflict = ttc is not None
        expected = fx["expected_conflict"]
        if predicted_conflict and expected:
            tp += 1
        elif predicted_conflict and not expected:
            fp += 1
        elif not predicted_conflict and expected:
            fn += 1
        else:
            tn += 1
        details.append(
            {
                "fixture": fx["name"],
                "expected": expected,
                "predicted": predicted_conflict,
                "ttc_sec": round(ttc, 3) if ttc is not None else None,
                "min_sep_m": round(min_sep, 3) if min_sep is not None else None,
                "reason": reason,
            }
        )

    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
    f1 = (
        round((2 * precision * recall) / (precision + recall), 4)
        if (precision is not None and recall is not None and (precision + recall) > 0)
        else None
    )

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "fixture_count": len(fixtures),
        "target_f1": 0.80,
        "target_met": (f1 is not None and f1 >= 0.80),
        "caveat": "Evaluated on deterministic mathematical trajectory fixtures, not held-out field ground truth.",
        "details": details,
    }


def _compute_iou(a: list[float], b: tuple[float, float, float, float]) -> float:
    xx1 = max(a[0], b[0])
    yy1 = max(a[1], b[1])
    xx2 = min(a[2], b[2])
    yy2 = min(a[3], b[3])
    inter = max(0.0, xx2 - xx1) * max(0.0, yy2 - yy1)
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 1e-6 else 0.0


def run_object_detection_benchmark(confidence_threshold: float = 0.35) -> dict[str, Any]:
    """Run real YOLO detector against annotated fixture images in sample_data/annotations/."""
    ann_path = ROOT_DIR / "sample_data" / "annotations" / "detection_fixtures.json"
    if not ann_path.exists():
        return {
            "status": "no_annotations",
            "message": f"Annotation file not found at {ann_path}.",
        }

    detector = RoadObjectDetector()
    detector.load()

    data = json.loads(ann_path.read_text(encoding="utf-8"))
    images = data.get("images", [])
    tp = fp = fn = 0
    per_image = []
    t0 = time.perf_counter()

    for item in images:
        img_rel = item["file"]
        img_file = (ROOT_DIR / "sample_data" / img_rel).resolve()
        if not img_file.exists():
            continue
        frame = cv2.imread(str(img_file))
        if frame is None:
            continue
        dets = [d for d in detector.detect_frame(frame, confidence_threshold) if d.confidence >= confidence_threshold]
        gt_boxes = item.get("annotations", [])
        matched_gt = set()
        img_tp = 0
        for d in dets:
            best_iou = 0.0
            best_idx = -1
            for idx, gt in enumerate(gt_boxes):
                if idx in matched_gt:
                    continue
                if gt["class_name"] != d.class_name:
                    continue
                iou = _compute_iou(gt["bbox"], d.bbox)
                if iou > best_iou:
                    best_iou = iou
                    best_idx = idx
            if best_iou >= 0.45 and best_idx >= 0:
                matched_gt.add(best_idx)
                img_tp += 1
            else:
                fp += 1
        tp += img_tp
        img_fn = len(gt_boxes) - len(matched_gt)
        fn += img_fn
        per_image.append(
            {
                "file": img_rel,
                "gt_count": len(gt_boxes),
                "det_count": len(dets),
                "tp": img_tp,
                "fn": img_fn,
            }
        )

    elapsed = max(1e-3, time.perf_counter() - t0)
    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
    f1 = (
        round((2 * precision * recall) / (precision + recall), 4)
        if (precision is not None and recall is not None and (precision + recall) > 0)
        else None
    )

    return {
        "model_name": detector.model_name,
        "model_version": detector.model_version,
        "confidence_threshold": confidence_threshold,
        "images_evaluated": len(per_image),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "elapsed_seconds": round(elapsed, 3),
        "per_image": per_image,
        "limitations": data.get("notes", "Small annotated validation sample; not representative of all lighting/weather conditions."),
    }
