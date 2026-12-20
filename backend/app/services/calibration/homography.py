"""Camera ground-plane homography calibration and speed estimation."""

from dataclasses import dataclass
from itertools import combinations
from typing import Optional

import cv2
import numpy as np


@dataclass
class CalibrationResult:
    is_valid: bool
    quality_label: str
    homography_matrix: Optional[list[list[float]]]
    reprojection_error_px: Optional[float]
    notes: str


def _has_collinear_triple(points: np.ndarray, min_area: float = 1e-3) -> bool:
    """Return True if any 3 of 4+ points are nearly collinear."""
    n = len(points)
    if n < 3:
        return True
    collinear_count = 0
    total_triples = 0
    for i, j, k in combinations(range(n), 3):
        total_triples += 1
        p1, p2, p3 = points[i], points[j], points[k]
        area2 = abs((p2[0] - p1[0]) * (p3[1] - p1[1]) - (p2[1] - p1[1]) * (p3[0] - p1[0]))
        if area2 < min_area:
            collinear_count += 1
    # If all triples or majority are collinear, non-collinear assumption fails
    return collinear_count > (total_triples // 2) or (n == 4 and collinear_count > 0)


def compute_homography_calibration(
    image_points: list[list[float]],
    ground_points: list[list[float]],
) -> CalibrationResult:
    """Compute and validate image-to-ground homography from >=4 non-collinear point pairs."""
    if len(image_points) < 4 or len(ground_points) < 4:
        return CalibrationResult(
            is_valid=False,
            quality_label="invalid",
            homography_matrix=None,
            reprojection_error_px=None,
            notes="At least 4 non-collinear point pairs are required for homography estimation.",
        )
    if len(image_points) != len(ground_points):
        return CalibrationResult(
            is_valid=False,
            quality_label="invalid",
            homography_matrix=None,
            reprojection_error_px=None,
            notes="Image points and ground points counts must match.",
        )

    src = np.asarray(image_points, dtype=np.float64)
    dst = np.asarray(ground_points, dtype=np.float64)

    if _has_collinear_triple(src, min_area=50.0):
        return CalibrationResult(
            is_valid=False,
            quality_label="invalid_collinear_image",
            homography_matrix=None,
            reprojection_error_px=None,
            notes="Image reference points are collinear or too close together.",
        )

    if _has_collinear_triple(dst, min_area=0.25):
        return CalibrationResult(
            is_valid=False,
            quality_label="invalid_collinear_ground",
            homography_matrix=None,
            reprojection_error_px=None,
            notes="Ground-plane coordinates (metres) are collinear.",
        )

    method = 0 if len(src) == 4 else cv2.RANSAC
    H, _ = cv2.findHomography(src, dst, method=method, ransacReprojThreshold=1.5)
    if H is None:
        return CalibrationResult(
            is_valid=False,
            quality_label="invalid",
            homography_matrix=None,
            reprojection_error_px=None,
            notes="OpenCV failed to solve a homography matrix.",
        )

    det = float(np.linalg.det(H))
    if abs(det) < 1e-10 or not np.isfinite(det):
        return CalibrationResult(
            is_valid=False,
            quality_label="degenerate_matrix",
            homography_matrix=None,
            reprojection_error_px=None,
            notes="Homography matrix is singular or ill-conditioned.",
        )

    H_inv = np.linalg.inv(H)
    dst_hom = np.hstack([dst, np.ones((len(dst), 1), dtype=np.float64)])
    proj = (H_inv @ dst_hom.T).T
    if np.any(np.abs(proj[:, 2]) < 1e-9):
        return CalibrationResult(
            is_valid=False,
            quality_label="degenerate_projection",
            homography_matrix=None,
            reprojection_error_px=None,
            notes="Reprojection denominator approached zero.",
        )

    reproj_xy = proj[:, :2] / proj[:, 2:3]
    errors_px = np.linalg.norm(reproj_xy - src, axis=1)
    rms_error_px = float(np.sqrt(np.mean(errors_px ** 2)))

    if rms_error_px < 3.0:
        quality = "excellent"
    elif rms_error_px < 10.0:
        quality = "acceptable"
    elif rms_error_px < 25.0:
        quality = "marginal"
    else:
        return CalibrationResult(
            is_valid=False,
            quality_label="poor_reprojection",
            homography_matrix=H.tolist(),
            reprojection_error_px=rms_error_px,
            notes=f"Reprojection RMS error ({rms_error_px:.2f} px) is too high for reliable metric mapping.",
        )

    return CalibrationResult(
        is_valid=True,
        quality_label=quality,
        homography_matrix=[[float(c) for c in row] for row in H.tolist()],
        reprojection_error_px=rms_error_px,
        notes=f"Valid planar homography with {rms_error_px:.2f} px RMS reprojection error ({quality}).",
    )


def pixel_to_ground(homography_matrix: list[list[float]], px: float, py: float) -> Optional[tuple[float, float]]:
    """Map an image pixel point (px, py) to ground-plane metres (gx, gy)."""
    H = np.asarray(homography_matrix, dtype=np.float64)
    vec = H @ np.array([px, py, 1.0], dtype=np.float64)
    if abs(float(vec[2])) < 1e-9:
        return None
    gx = float(vec[0] / vec[2])
    gy = float(vec[1] / vec[2])
    if not (np.isfinite(gx) and np.isfinite(gy)):
        return None
    return (gx, gy)


def convert_mps_to_kmh(speed_mps: float) -> float:
    """Convert speed from metres per second to km/h using exact 3.6 factor."""
    return float(speed_mps * 3.6)


def estimate_ground_velocity(
    points_m: list[tuple[float, float]],
    timestamps_sec: list[float],
) -> tuple[Optional[float], Optional[float], Optional[float]]:
    """Estimate smoothed ground velocity (vx, vy in m/s) and speed (km/h) over recent trajectory points."""
    if len(points_m) < 2 or len(points_m) != len(timestamps_sec):
        return (None, None, None)

    dt = timestamps_sec[-1] - timestamps_sec[0]
    if dt <= 1e-3:
        return (None, None, None)

    # Linear regression slope across window reduces single-frame jitter
    t = np.asarray(timestamps_sec, dtype=np.float64) - timestamps_sec[0]
    xs = np.asarray([p[0] for p in points_m], dtype=np.float64)
    ys = np.asarray([p[1] for p in points_m], dtype=np.float64)

    t_mean = np.mean(t)
    denom = float(np.sum((t - t_mean) ** 2))
    if denom <= 1e-6:
        return (None, None, None)

    vx = float(np.sum((t - t_mean) * (xs - np.mean(xs))) / denom)
    vy = float(np.sum((t - t_mean) * (ys - np.mean(ys))) / denom)
    speed_mps = float(np.hypot(vx, vy))
    speed_kmh = convert_mps_to_kmh(speed_mps)
    if speed_kmh > 180.0:
        # Reject physically implausible tracking jumps
        return (None, None, None)
    return (vx, vy, speed_kmh)
