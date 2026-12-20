"""Generate deterministic synthetic sample footage and detection benchmark fixtures."""

import json
from pathlib import Path
import cv2
import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[1]
FIXTURES_DIR = ROOT_DIR / "sample_data" / "fixtures"
ANNOTATIONS_DIR = ROOT_DIR / "sample_data" / "annotations"


def _draw_road_background(width: int = 640, height: int = 480) -> np.ndarray:
    img = np.full((height, width, 3), (42, 48, 56), dtype=np.uint8)
    # Crosswalk stripes
    for x in range(180, 460, 40):
        cv2.rectangle(img, (x, 210), (x + 22, 290), (225, 228, 232), -1)
    # Lane dividers
    cv2.line(img, (0, 200), (width, 200), (190, 190, 170), 2)
    cv2.line(img, (0, 305), (width, 305), (190, 190, 170), 2)
    # Calibration reference markers (known 12m x 8m rectangle)
    for pt in [(120, 160), (520, 160), (540, 360), (100, 360)]:
        cv2.circle(img, pt, 5, (0, 220, 255), -1)
    return img


def generate_synthetic_video(out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
    writer = cv2.VideoWriter(str(out_path), fourcc, 15.0, (640, 480))
    for i in range(60):
        frame = _draw_road_background(640, 480)
        # Pedestrian crossing top-to-bottom near center
        ped_y = 140 + i * 3
        cv2.rectangle(frame, (305, ped_y), (328, ped_y + 46), (70, 210, 255), -1)
        # Approaching car from left
        car_x = 40 + i * 7
        cv2.rectangle(frame, (car_x, 235), (car_x + 76, 278), (60, 90, 230), -1)
        # Approaching motorcycle from right
        moto_x = 560 - i * 6
        cv2.rectangle(frame, (moto_x, 208), (moto_x + 42, 232), (80, 235, 170), -1)
        cv2.putText(
            frame,
            f"SYNTHETIC TEST CLIP | frame {i:03d}",
            (16, 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (220, 235, 245),
            2,
        )
        writer.write(frame)
    writer.release()


def generate_detection_fixtures() -> Path:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    ANNOTATIONS_DIR.mkdir(parents=True, exist_ok=True)

    f1 = _draw_road_background(640, 480)
    cv2.rectangle(f1, (290, 215), (325, 285), (70, 210, 255), -1)
    cv2.rectangle(f1, (140, 230), (235, 280), (60, 90, 230), -1)
    f1_path = FIXTURES_DIR / "frame_01_urban_crossing.jpg"
    cv2.imwrite(str(f1_path), f1)

    f2 = _draw_road_background(640, 480)
    cv2.rectangle(f2, (360, 205), (415, 242), (80, 235, 170), -1)
    cv2.rectangle(f2, (200, 245), (305, 298), (180, 140, 60), -1)
    f2_path = FIXTURES_DIR / "frame_02_mixed_traffic.jpg"
    cv2.imwrite(str(f2_path), f2)

    manifest = {
        "schema_version": "1.0",
        "source_type": "synthetic_test_fixtures",
        "notes": (
            "Synthetic geometric road-scene fixtures for schema and pipeline regression checks. "
            "Not real CCTV/dashcam imagery; real-world YOLOv8n accuracy must be measured on authorized field clips."
        ),
        "images": [
            {
                "file": "fixtures/frame_01_urban_crossing.jpg",
                "annotations": [
                    {"class_name": "pedestrian", "bbox": [290, 215, 325, 285]},
                    {"class_name": "car", "bbox": [140, 230, 235, 280]},
                ],
            },
            {
                "file": "fixtures/frame_02_mixed_traffic.jpg",
                "annotations": [
                    {"class_name": "motorcycle", "bbox": [360, 205, 415, 242]},
                    {"class_name": "car", "bbox": [200, 245, 305, 298]},
                ],
            },
        ],
    }
    ann_path = ANNOTATIONS_DIR / "detection_fixtures.json"
    ann_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return ann_path


def main() -> int:
    vid_path = FIXTURES_DIR / "synthetic_intersection.avi"
    generate_synthetic_video(vid_path)
    ann_path = generate_detection_fixtures()
    print(f"[ok] Generated synthetic clip: {vid_path}")
    print(f"[ok] Generated detection fixtures: {ann_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
