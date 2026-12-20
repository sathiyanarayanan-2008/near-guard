"""ByteTrack-style multi-object tracker with two-stage association and Kalman filtering."""

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
from scipy.optimize import linear_sum_assignment

from app.services.vision.detector import Detection


def _xyxy_to_xyah(bbox: tuple[float, float, float, float]) -> np.ndarray:
    x1, y1, x2, y2 = bbox
    w = max(1.0, x2 - x1)
    h = max(1.0, y2 - y1)
    cx = x1 + w * 0.5
    cy = y1 + h * 0.5
    a = w / h
    return np.array([cx, cy, a, h], dtype=np.float64)


def _xyah_to_xyxy(xyah: np.ndarray) -> tuple[float, float, float, float]:
    cx, cy, a, h = float(xyah[0]), float(xyah[1]), float(xyah[2]), max(1.0, float(xyah[3]))
    w = max(1.0, a * h)
    return (cx - w * 0.5, cy - h * 0.5, cx + w * 0.5, cy + h * 0.5)


def compute_iou_matrix(boxes_a: list[tuple[float, float, float, float]], boxes_b: list[tuple[float, float, float, float]]) -> np.ndarray:
    """Compute pairwise IoU matrix between two lists of xyxy bounding boxes."""
    if not boxes_a or not boxes_b:
        return np.zeros((len(boxes_a), len(boxes_b)), dtype=np.float64)

    a = np.asarray(boxes_a, dtype=np.float64)
    b = np.asarray(boxes_b, dtype=np.float64)
    xx1 = np.maximum(a[:, None, 0], b[None, :, 0])
    yy1 = np.maximum(a[:, None, 1], b[None, :, 1])
    xx2 = np.minimum(a[:, None, 2], b[None, :, 2])
    yy2 = np.minimum(a[:, None, 3], b[None, :, 3])

    inter_w = np.maximum(0.0, xx2 - xx1)
    inter_h = np.maximum(0.0, yy2 - yy1)
    inter_area = inter_w * inter_h

    area_a = np.maximum(0.0, a[:, 2] - a[:, 0]) * np.maximum(0.0, a[:, 3] - a[:, 1])
    area_b = np.maximum(0.0, b[:, 2] - b[:, 0]) * np.maximum(0.0, b[:, 3] - b[:, 1])
    union = area_a[:, None] + area_b[None, :] - inter_area
    return np.where(union > 1e-6, inter_area / union, 0.0)


class SimpleKalmanBox:
    """Constant-velocity 8-state Kalman filter for bounding boxes [cx, cy, a, h, vx, vy, va, vh]."""

    def __init__(self, xyah: np.ndarray) -> None:
        self.x = np.zeros(8, dtype=np.float64)
        self.x[:4] = xyah
        self.P = np.eye(8, dtype=np.float64) * 10.0
        self.P[4:, 4:] *= 100.0
        self.F = np.eye(8, dtype=np.float64)
        for i in range(4):
            self.F[i, i + 4] = 1.0
        self.H = np.zeros((4, 8), dtype=np.float64)
        for i in range(4):
            self.H[i, i] = 1.0
        self.Q = np.eye(8, dtype=np.float64) * 0.05
        self.Q[4:, 4:] *= 0.25
        self.R = np.eye(4, dtype=np.float64) * 1.5

    def predict(self) -> np.ndarray:
        self.x = self.F @ self.x
        self.P = self.F @ self.P @ self.F.T + self.Q
        self.x[2] = max(0.05, self.x[2])
        self.x[3] = max(2.0, self.x[3])
        return self.x[:4].copy()

    def update(self, xyah: np.ndarray) -> None:
        y = xyah - (self.H @ self.x)
        S = self.H @ self.P @ self.H.T + self.R
        K = self.P @ self.H.T @ np.linalg.inv(S)
        self.x = self.x + (K @ y)
        I = np.eye(8, dtype=np.float64)
        self.P = (I - K @ self.H) @ self.P


@dataclass
class TrackPoint:
    frame_index: int
    timestamp_sec: float
    bbox: tuple[float, float, float, float]
    bottom_center: tuple[float, float]
    confidence: float
    is_interpolated: bool = False


@dataclass
class STrack:
    track_id: int
    class_name: str
    kalman: SimpleKalmanBox
    confidence: float
    start_frame: int
    last_frame: int
    hits: int = 1
    age: int = 1
    time_since_update: int = 0
    missing_frames: int = 0
    occlusion_flag: bool = False
    confidences: list[float] = field(default_factory=list)
    history: list[TrackPoint] = field(default_factory=list)

    @property
    def current_bbox(self) -> tuple[float, float, float, float]:
        return _xyah_to_xyxy(self.kalman.x[:4])

    @property
    def avg_confidence(self) -> float:
        return float(sum(self.confidences) / len(self.confidences)) if self.confidences else self.confidence

    @property
    def quality_score(self) -> float:
        """Compute track quality in [0, 1] from continuity, confidence, and duration."""
        continuity = self.hits / max(1, (self.last_frame - self.start_frame + 1))
        length_factor = min(1.0, self.hits / 8.0)
        return float(np.clip(0.45 * self.avg_confidence + 0.35 * continuity + 0.20 * length_factor, 0.0, 1.0))


class ByteTracker:
    """Two-stage ByteTrack multi-object tracker."""

    def __init__(
        self,
        high_thresh: float = 0.45,
        low_thresh: float = 0.15,
        match_iou_thresh: float = 0.25,
        low_iou_thresh: float = 0.20,
        max_time_lost: int = 18,
    ) -> None:
        self.high_thresh = high_thresh
        self.low_thresh = low_thresh
        self.match_iou_thresh = match_iou_thresh
        self.low_iou_thresh = low_iou_thresh
        self.max_time_lost = max_time_lost
        self._next_id = 1
        self._tracks: list[STrack] = []
        self.finished_tracks: list[STrack] = []

    def _associate(
        self,
        tracks: list[STrack],
        detections: list[Detection],
        iou_thresh: float,
    ) -> tuple[list[tuple[int, int]], list[int], list[int]]:
        if not tracks or not detections:
            return [], list(range(len(tracks))), list(range(len(detections)))

        track_boxes = [t.current_bbox for t in tracks]
        det_boxes = [d.bbox for d in detections]
        iou = compute_iou_matrix(track_boxes, det_boxes)

        # Class-consistency penalty: discourage matching pedestrian to car, etc.
        for i, trk in enumerate(tracks):
            for j, det in enumerate(detections):
                if trk.class_name != det.class_name:
                    iou[i, j] *= 0.25

        cost = 1.0 - iou
        row_ind, col_ind = linear_sum_assignment(cost)

        matches: list[tuple[int, int]] = []
        unmatched_tracks = set(range(len(tracks)))
        unmatched_dets = set(range(len(detections)))

        for r, c in zip(row_ind, col_ind):
            if iou[r, c] >= iou_thresh:
                matches.append((int(r), int(c)))
                unmatched_tracks.discard(int(r))
                unmatched_dets.discard(int(c))

        return matches, sorted(unmatched_tracks), sorted(unmatched_dets)

    def update(self, detections: list[Detection], frame_index: int, timestamp_sec: float) -> list[STrack]:
        """Update tracks for the current frame and return active tracks observed on this frame."""
        for trk in self._tracks:
            trk.kalman.predict()
            trk.age += 1
            trk.time_since_update += 1

        high_dets = [d for d in detections if d.confidence >= self.high_thresh]
        low_dets = [d for d in detections if self.low_thresh <= d.confidence < self.high_thresh]

        # Stage 1: match all tracked & recently lost tracks with high-confidence detections
        matches_1, unmatched_trk_idx, unmatched_high_idx = self._associate(
            self._tracks, high_dets, self.match_iou_thresh
        )

        active_this_frame: list[STrack] = []
        for t_idx, d_idx in matches_1:
            trk = self._tracks[t_idx]
            det = high_dets[d_idx]
            self._apply_detection(trk, det, frame_index, timestamp_sec)
            active_this_frame.append(trk)

        # Stage 2: ByteTrack core — match remaining unmatched tracks against low-confidence detections
        rem_tracks = [self._tracks[i] for i in unmatched_trk_idx]
        matches_2, unmatched_trk_idx_2, _ = self._associate(
            rem_tracks, low_dets, self.low_iou_thresh
        )
        for r_idx, d_idx in matches_2:
            trk = rem_tracks[r_idx]
            det = low_dets[d_idx]
            self._apply_detection(trk, det, frame_index, timestamp_sec)
            active_this_frame.append(trk)

        still_unmatched = [rem_tracks[i] for i in unmatched_trk_idx_2]
        surviving_tracks: list[STrack] = []
        for trk in self._tracks:
            if trk in still_unmatched:
                trk.missing_frames += 1
                if trk.missing_frames >= 2:
                    trk.occlusion_flag = True
                if trk.time_since_update <= self.max_time_lost:
                    surviving_tracks.append(trk)
                else:
                    self.finished_tracks.append(trk)
            else:
                surviving_tracks.append(trk)

        # Initialize new tracks from remaining unmatched high-confidence detections
        for d_idx in unmatched_high_idx:
            det = high_dets[d_idx]
            new_trk = self._init_track(det, frame_index, timestamp_sec)
            surviving_tracks.append(new_trk)
            active_this_frame.append(new_trk)

        # Check pairwise box overlap for occlusion indicator among active tracks
        if len(active_this_frame) > 1:
            iou_active = compute_iou_matrix(
                [t.current_bbox for t in active_this_frame],
                [t.current_bbox for t in active_this_frame],
            )
            np.fill_diagonal(iou_active, 0.0)
            for idx, trk in enumerate(active_this_frame):
                if float(np.max(iou_active[idx])) > 0.30:
                    trk.occlusion_flag = True

        self._tracks = surviving_tracks
        return active_this_frame

    def _init_track(self, det: Detection, frame_index: int, timestamp_sec: float) -> STrack:
        tid = self._next_id
        self._next_id += 1
        x1, y1, x2, y2 = det.bbox
        bc = ((x1 + x2) * 0.5, y2)
        kf = SimpleKalmanBox(_xyxy_to_xyah(det.bbox))
        trk = STrack(
            track_id=tid,
            class_name=det.class_name,
            kalman=kf,
            confidence=det.confidence,
            start_frame=frame_index,
            last_frame=frame_index,
            hits=1,
            confidences=[det.confidence],
            history=[
                TrackPoint(
                    frame_index=frame_index,
                    timestamp_sec=timestamp_sec,
                    bbox=det.bbox,
                    bottom_center=bc,
                    confidence=det.confidence,
                )
            ],
        )
        return trk

    def _apply_detection(self, trk: STrack, det: Detection, frame_index: int, timestamp_sec: float) -> None:
        trk.kalman.update(_xyxy_to_xyah(det.bbox))
        trk.confidence = det.confidence
        trk.confidences.append(det.confidence)
        trk.last_frame = frame_index
        trk.hits += 1
        trk.time_since_update = 0
        x1, y1, x2, y2 = det.bbox
        bc = ((x1 + x2) * 0.5, y2)
        trk.history.append(
            TrackPoint(
                frame_index=frame_index,
                timestamp_sec=timestamp_sec,
                bbox=det.bbox,
                bottom_center=bc,
                confidence=det.confidence,
            )
        )

    def finalize(self) -> list[STrack]:
        """Return all tracks collected across the video (minimum 2 hits or active)."""
        all_tracks = self.finished_tracks + self._tracks
        return sorted(all_tracks, key=lambda t: t.track_id)
