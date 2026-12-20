"""End-to-end verification script for NearGuard AI (API + SUMO + Benchmarks + Reports)."""

from pathlib import Path
import sys
import tempfile

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, get_db  # noqa: E402
from app.main import create_app  # noqa: E402


def main() -> int:
    sample_video = ROOT_DIR / "sample_data" / "fixtures" / "synthetic_intersection.avi"
    if not sample_video.exists():
        print(f"[error] Missing {sample_video}; run `python scripts/generate_sample_data.py` first.")
        return 1

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        import os

        os.environ["DATABASE_URL"] = f"sqlite:///{(tmp_path / 'e2e.db').as_posix()}"
        os.environ["STORAGE_DIR"] = str(tmp_path / "storage")
        os.environ["SIMULATION_OUTPUT_DIR"] = str(tmp_path / "simulations")
        os.environ["LOCAL_DEMO_MODE"] = "true"
        get_settings.cache_clear()
        get_settings().ensure_directories()

        engine = create_engine(os.environ["DATABASE_URL"], connect_args={"check_same_thread": False})
        SessionTesting = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
        Base.metadata.create_all(bind=engine)
        app = create_app()

        def override_db():
            db = SessionTesting()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_db

        with TestClient(app) as client:
            health = client.get("/api/health")
            assert health.status_code == 200, health.text
            print("[ok] /api/health:", health.json()["status"])

            deps = client.get("/api/system/dependencies")
            assert deps.status_code == 200, deps.text
            deps_json = deps.json()
            print("[ok] OpenCV:", deps_json["opencv"]["available"])
            print("[ok] SUMO:", deps_json["sumo"]["available"], deps_json["sumo"]["version"])
            print("[ok] YOLOv8:", deps_json["yolo_model"]["available"], deps_json["yolo_model"]["details"])

            with sample_video.open("rb") as fh:
                up = client.post(
                    "/api/videos/upload",
                    files={"file": ("synthetic_intersection.avi", fh, "video/x-msvideo")},
                    data={
                        "camera_identifier": "CAM-E2E-01",
                        "site_label": "Synthetic E2E Crossing",
                        "source_type": "synthetic_test",
                    },
                )
            assert up.status_code == 201, up.text
            vid = up.json()
            print("[ok] Uploaded video:", vid["id"], f"{vid['width']}x{vid['height']} @ {vid['fps']} fps")

            cal = client.post(
                "/api/calibrations",
                json={
                    "video_id": vid["id"],
                    "image_points": [[120, 160], [520, 160], [540, 360], [100, 360]],
                    "ground_points": [[0, 0], [12, 0], [12, 8], [0, 8]],
                },
            )
            assert cal.status_code == 201 and cal.json()["is_valid"], cal.text
            print("[ok] Calibration valid:", cal.json()["id"])

            bench = client.post(
                "/api/benchmarks",
                json={"benchmark_type": "near_miss_fixtures", "confidence_threshold": 0.35},
            )
            assert bench.status_code == 201, bench.text
            print("[ok] Near-miss fixture benchmark F1:", bench.json()["metrics"]["f1"])

            if deps_json["yolo_model"]["available"]:
                det_bench = client.post(
                    "/api/benchmarks",
                    json={"benchmark_type": "object_detection", "confidence_threshold": 0.35},
                )
                assert det_bench.status_code == 201, det_bench.text
                print("[ok] Detection benchmark images:", det_bench.json()["metrics"].get("images_evaluated"))

            if deps_json["sumo"]["available"] and deps_json["traci"]["available"]:
                sim = client.post(
                    "/api/simulations/compare-pair",
                    json={
                        "approach_speed_baseline_kmh": 50,
                        "approach_speed_intervention_kmh": 30,
                        "vehicle_demand_vph": 360,
                        "motorcycle_share": 0.35,
                        "pedestrian_demand_pph": 150,
                        "seeds": [42],
                        "duration_sec": 90,
                        "include_crossing_protection": True,
                    },
                )
                assert sim.status_code == 200, sim.text
                sim_json = sim.json()
                print(
                    "[ok] SUMO comparison executed:",
                    len(sim_json["runs"]),
                    "runs; baseline rate:",
                    sim_json["runs"][0].get("conflict_rate_per_1000"),
                )
            else:
                print("[skip] SUMO not available on host; skipped simulation pair test.")

        print("[ok] E2E verification passed.")
        engine.dispose()

    get_settings.cache_clear()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
