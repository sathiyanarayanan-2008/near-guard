"""Ultralytics YOLOv8 road-user object detection service."""

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Any, Optional

import numpy as np

from app.core.config import BACKEND_DIR, get_settings

# Keep Ultralytics runtime config inside the project data dir so restricted/sandboxed
# environments without AppData write access can still import ultralytics cleanly.
_DEFAULT_YOLO_CFG_DIR = BACKEND_DIR / "data" / "ultralytics"
_DEFAULT_YOLO_CFG_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("YOLO_CONFIG_DIR", str(_DEFAULT_YOLO_CFG_DIR))

# COCO class IDs mapped to NearGuard road-user labels while preserving raw COCO names.
COCO_ROAD_CLASSES: dict[int, str] = {
    0: "pedestrian",  # COCO: person
    1: "bicycle",
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
}

VULNERABLE_ROAD_USERS = {"pedestrian", "bicycle", "motorcycle"}
MOTOR_VEHICLES = {"car", "bus", "truck", "motorcycle"}


@dataclass
class Detection:
    bbox: tuple[float, float, float, float]  # x1, y1, x2, y2
    confidence: float
    class_id: int
    class_name: str
    raw_coco_name: str


class RoadObjectDetector:
    """Wrapper around Ultralytics YOLO for real frame inference."""

    def __init__(self, model_path: Optional[Path] = None) -> None:
        settings = get_settings()
        self.model_path = model_path or settings.model_path
        self._model: Any = None
        self._model_version = "ultralytics-unknown"
        self._load_error: Optional[str] = None

    def check_health(self) -> dict[str, Any]:
        """Check whether Ultralytics and model weights are available without fabricating success."""
        try:
            import ultralytics

            ver = getattr(ultralytics, "__version__", "unknown")
        except Exception as exc:
            return {
                "available": False,
                "version": None,
                "details": f"Ultralytics import failed: {exc}",
                "setup_hint": "Install ultralytics via `pip install -r backend/requirements.txt`.",
            }

        if not self.model_path.exists():
            return {
                "available": False,
                "version": f"yolov8n (ultralytics {ver})",
                "details": f"Model weights not found at {self.model_path}.",
                "setup_hint": "Run `python scripts/download_models.py` to download yolov8n.pt weights.",
            }

        return {
            "available": True,
            "version": f"yolov8n (ultralytics {ver})",
            "details": f"Weights ready at {self.model_path.name} ({self.model_path.stat().st_size // 1024} KB).",
            "setup_hint": None,
        }

    def load(self) -> None:
        """Load the YOLO model from disk; raises RuntimeError if unavailable."""
        if self._model is not None:
            return
        try:
            import ultralytics
            from ultralytics import YOLO
        except Exception as exc:
            raise RuntimeError(f"Ultralytics package unavailable: {exc}") from exc

        if not self.model_path.exists():
            raise RuntimeError(
                f"YOLO model weights missing at '{self.model_path}'. "
                "Run `python scripts/download_models.py` first; NearGuard AI never fabricates detections."
            )

        self._model = YOLO(str(self.model_path))
        self._model_version = f"ultralytics-{getattr(ultralytics, '__version__', 'unknown')}"

    @property
    def model_name(self) -> str:
        return self.model_path.stem

    @property
    def model_version(self) -> str:
        return self._model_version

    def detect_frame(self, frame_bgr: np.ndarray, confidence_threshold: float = 0.35) -> list[Detection]:
        """Run actual inference on one BGR video frame and return road-user detections."""
        if self._model is None:
            self.load()

        # Run inference at low floor (0.15) so ByteTrack can use low-confidence boxes in Stage 2,
        # while still recording caller's confidence threshold downstream.
        low_floor = min(0.15, float(confidence_threshold))
        results = self._model.predict(
            source=frame_bgr,
            conf=low_floor,
            classes=list(COCO_ROAD_CLASSES.keys()),
            verbose=False,
            device="cpu",
        )
        detections: list[Detection] = []
        if not results:
            return detections

        res = results[0]
        if res.boxes is None:
            return detections

        boxes = res.boxes
        xyxy = boxes.xyxy.cpu().numpy()
        confs = boxes.conf.cpu().numpy()
        clss = boxes.cls.cpu().numpy().astype(int)
        names = getattr(res, "names", {}) or {}

        for box, conf, cls_id in zip(xyxy, confs, clss):
            if cls_id not in COCO_ROAD_CLASSES:
                continue
            x1, y1, x2, y2 = [float(v) for v in box]
            detections.append(
                Detection(
                    bbox=(x1, y1, x2, y2),
                    confidence=float(conf),
                    class_id=int(cls_id),
                    class_name=COCO_ROAD_CLASSES[cls_id],
                    raw_coco_name=str(names.get(cls_id, COCO_ROAD_CLASSES[cls_id])),
                )
            )
        return detections
