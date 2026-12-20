"""Download and verify Ultralytics YOLOv8n weights for NearGuard AI."""

import argparse
import os
from pathlib import Path
import shutil
import sys
import urllib.request

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_MODEL_PATH = ROOT_DIR / "backend" / "models" / "yolov8n.pt"
ULTRALYTICS_RELEASE_URL = "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt"


def download_yolov8n(target_path: Path, force: bool = False) -> Path:
    target_path = target_path.resolve()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    if target_path.exists() and not force:
        size_kb = target_path.stat().st_size // 1024
        print(f"[ok] Model weights already present at {target_path} ({size_kb} KB).")
        return target_path

    cfg_dir = ROOT_DIR / "backend" / "data" / "ultralytics"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("YOLO_CONFIG_DIR", str(cfg_dir))

    print(f"[info] Downloading yolov8n.pt to {target_path} ...")
    tmp_path = target_path.with_suffix(".pt.part")
    try:
        urllib.request.urlretrieve(ULTRALYTICS_RELEASE_URL, tmp_path)
        shutil.move(str(tmp_path), str(target_path))
    except Exception as exc:
        if tmp_path.exists():
            tmp_path.unlink()
        print(f"[warn] Direct release download failed ({exc}); trying Ultralytics loader...")
        from ultralytics import YOLO

        cwd_orig = Path.cwd()
        try:
            os.chdir(target_path.parent)
            YOLO("yolov8n.pt")
        finally:
            os.chdir(cwd_orig)

    if not target_path.exists() or target_path.stat().st_size < 1_000_000:
        raise RuntimeError(f"Model download incomplete or invalid at {target_path}")

    # Verify model loads via Ultralytics
    from ultralytics import YOLO

    YOLO(str(target_path))
    print(f"[ok] Verified yolov8n.pt at {target_path} ({target_path.stat().st_size // 1024} KB).")
    return target_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Download YOLOv8n weights for NearGuard AI.")
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_MODEL_PATH,
        help="Destination path for yolov8n.pt (default: backend/models/yolov8n.pt)",
    )
    parser.add_argument("--force", action="store_true", help="Re-download even if file already exists.")
    args = parser.parse_args()

    try:
        download_yolov8n(args.output, force=args.force)
        return 0
    except Exception as exc:
        print(f"[error] Failed to download YOLOv8n weights: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
