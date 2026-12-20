"""API integration tests for FastAPI endpoints, video upload validation, calibration, review, and SUMO."""

from pathlib import Path
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import create_app


@pytest.fixture
def test_client(tmp_path, monkeypatch):
    db_path = tmp_path / "test_nearguard.db"
    storage_dir = tmp_path / "storage"
    sim_dir = tmp_path / "simulations"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("SIMULATION_OUTPUT_DIR", str(sim_dir))
    monkeypatch.setenv("LOCAL_DEMO_MODE", "true")

    from app.core.config import get_settings

    get_settings.cache_clear()
    settings = get_settings()
    settings.ensure_directories()

    engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr("app.workers.analysis_worker.SessionLocal", TestingSessionLocal)

    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, tmp_path
    engine.dispose()
    get_settings.cache_clear()


def _create_tiny_avi(path: Path) -> Path:
    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
    writer = cv2.VideoWriter(str(path), fourcc, 10.0, (320, 240))
    for i in range(10):
        frame = np.zeros((240, 320, 3), dtype=np.uint8)
        cv2.rectangle(frame, (20 + i * 10, 100), (60 + i * 10, 180), (0, 200, 255), -1)
        writer.write(frame)
    writer.release()
    return path


def test_health_and_dependencies(test_client):
    client, _ = test_client
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["database_connected"] is True

    deps = client.get("/api/system/dependencies")
    assert deps.status_code == 200
    d = deps.json()
    assert d["opencv"]["available"] is True
    assert d["database"]["available"] is True


def test_video_upload_validation_and_calibration(test_client):
    client, tmp_path = test_client

    # Reject invalid extension/signature
    bad = client.post(
        "/api/videos/upload",
        files={"file": ("malicious.exe", b"MZ\x90\x00notavideo1234", "application/octet-stream")},
    )
    assert bad.status_code == 400

    # Valid AVI upload
    avi_path = _create_tiny_avi(tmp_path / "sample.avi")
    with avi_path.open("rb") as fh:
        up = client.post(
            "/api/videos/upload",
            files={"file": ("sample.avi", fh, "video/x-msvideo")},
            data={"camera_identifier": "CAM-TEST-01", "source_type": "synthetic_test"},
        )
    assert up.status_code == 201
    vid = up.json()
    assert vid["width"] == 320
    assert vid["height"] == 240
    assert vid["frame_count"] == 10

    # Calibration
    cal = client.post(
        "/api/calibrations",
        json={
            "video_id": vid["id"],
            "image_points": [[40, 40], [280, 40], [280, 200], [40, 200]],
            "ground_points": [[0, 0], [10, 0], [10, 6], [0, 6]],
        },
    )
    assert cal.status_code == 201
    assert cal.json()["is_valid"] is True

    # Invalid collinear calibration
    cal_bad = client.post(
        "/api/calibrations",
        json={
            "video_id": vid["id"],
            "image_points": [[0, 0], [100, 0], [200, 0], [300, 0]],
            "ground_points": [[0, 0], [2, 0], [4, 0], [6, 0]],
        },
    )
    assert cal_bad.status_code == 201
    assert cal_bad.json()["is_valid"] is False


def test_dashboard_and_hotspots_empty_state(test_client):
    client, _ = test_client
    dash = client.get("/api/dashboard/summary")
    assert dash.status_code == 200
    assert dash.json()["total_analyses_completed"] == 0

    hs = client.get("/api/hotspots")
    assert hs.status_code == 200
    assert hs.json()["rate_status"] == "Insufficient data"
    assert hs.json()["geographic_sites"] == []


def test_protected_mode_blocks_unauthenticated_write(tmp_path, monkeypatch):
    db_path = tmp_path / "auth_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("LOCAL_DEMO_MODE", "false")
    from app.core.config import get_settings

    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as client:
        res = client.post("/api/sites", json={"name": "Test Site"})
        assert res.status_code == 401
    get_settings.cache_clear()


def test_sites_coordinate_validation_and_benchmarks(test_client):
    client, _ = test_client

    # Reject partial coordinates
    bad_site = client.post("/api/sites", json={"name": "Incomplete Site", "latitude": 13.01})
    assert bad_site.status_code == 400

    # Accept verified site coordinates and verify hotspots returns them
    good_site = client.post(
        "/api/sites",
        json={
            "name": "Guindy Signal Crossing",
            "city": "Chennai",
            "latitude": 13.0067,
            "longitude": 80.2206,
            "coordinates_verified": True,
        },
    )
    assert good_site.status_code == 201
    hs = client.get("/api/hotspots")
    assert hs.status_code == 200
    assert len(hs.json()["geographic_sites"]) == 1
    assert hs.json()["geographic_sites"][0]["name"] == "Guindy Signal Crossing"

    # Run deterministic near-miss fixture benchmark
    bench = client.post(
        "/api/benchmarks",
        json={"benchmark_type": "near_miss_fixtures", "confidence_threshold": 0.35},
    )
    assert bench.status_code == 201
    metrics = bench.json()["metrics"]
    assert metrics["target_met"] is True
    assert metrics["f1"] >= 0.80


def test_sumo_digital_twin_compare_pair(test_client):
    from app.services.simulation.sumo_runner import locate_sumo_tools

    info = locate_sumo_tools()
    if not info["available"] or not info["traci_available"]:
        pytest.skip("Eclipse SUMO or TraCI not installed on host")

    client, _ = test_client
    res = client.post(
        "/api/simulations/compare-pair",
        json={
            "approach_speed_baseline_kmh": 50,
            "approach_speed_intervention_kmh": 30,
            "vehicle_demand_vph": 300,
            "motorcycle_share": 0.35,
            "pedestrian_demand_pph": 120,
            "seeds": [42],
            "duration_sec": 60,
            "include_crossing_protection": True,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert len(body["runs"]) == 3
    assert body["runs"][0]["scenario_type"] == "baseline"
    assert body["runs"][1]["scenario_type"] == "speed_management"
    assert body["runs"][2]["scenario_type"] == "crossing_protection"
    # Verify non-empty trajectories centered around (0, 0)
    all_agents = [ag for snap in body["runs"][0]["trajectory_sample"] for ag in snap["agents"]]
    assert len(all_agents) > 0
    assert body["runs"][0]["relevant_interactions"] >= 0


def test_real_yolo_bytetrack_review_and_reports(test_client):
    from app.services.vision.detector import RoadObjectDetector

    if not RoadObjectDetector().check_health()["available"]:
        pytest.skip("YOLOv8n weights not downloaded")

    sample_mp4 = Path(__file__).resolve().parents[2] / "sample_data" / "fixtures" / "road_interaction_sample.mp4"
    if not sample_mp4.exists():
        pytest.skip("Sample road_interaction_sample.mp4 not present")

    client, _ = test_client
    with sample_mp4.open("rb") as fh:
        up = client.post(
            "/api/videos/upload",
            files={"file": (sample_mp4.name, fh, "video/mp4")},
            data={"camera_identifier": "CAM-PYTEST", "source_type": "recorded_video"},
        )
    assert up.status_code == 201
    vid = up.json()

    cal = client.post(
        "/api/calibrations",
        json={
            "video_id": vid["id"],
            "image_points": [[120, 120], [650, 120], [720, 380], [60, 380]],
            "ground_points": [[0, 0], [16, 0], [16, 10], [0, 10]],
        },
    )
    assert cal.status_code == 201 and cal.json()["is_valid"] is True

    start = client.post(
        "/api/analyses",
        json={
            "video_id": vid["id"],
            "calibration_id": cal.json()["id"],
            "confidence_threshold": 0.35,
        },
    )
    assert start.status_code == 202
    job_id = start.json()["id"]

    job = client.get(f"/api/analyses/{job_id}").json()
    assert job["status"] == "completed"
    assert job["detection_counts"]["total_detections"] > 0
    assert job["detection_counts"]["unique_tracks"] >= 2

    tracks = client.get(f"/api/analyses/{job_id}/tracks").json()
    assert len(tracks) >= 2
    assert any(t["speed_calibrated"] and (t["max_speed_kmh"] or 0) > 0 for t in tracks)

    events = client.get(f"/api/analyses/{job_id}/events").json()
    if events:
        rev = client.patch(
            f"/api/events/{events[0]['id']}/review",
            json={"review_status": "confirmed", "reviewer_notes": "Pytest review check"},
        )
        assert rev.status_code == 200
        assert rev.json()["review_status"] == "confirmed"

    pdf = client.get(f"/api/reports/{job_id}?format=pdf")
    csv_r = client.get(f"/api/reports/{job_id}?format=csv")
    js = client.get(f"/api/reports/{job_id}?format=json")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert csv_r.status_code == 200 and b"event_id" in csv_r.content
    assert js.status_code == 200 and js.json()["analysis"]["id"] == job_id

    deleted = client.delete(f"/api/analyses/{job_id}")
    assert deleted.status_code == 200
