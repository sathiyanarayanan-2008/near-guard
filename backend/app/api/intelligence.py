"""Hotspots, Dashboard Summary, SUMO Digital Twin, Benchmarks, and Reports routes."""

from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_reviewer
from app.core.database import get_db
from app.models.entities import (
    AnalysisJob,
    BenchmarkRun,
    GeneratedReport,
    NearMissEvent,
    RoadSite,
    SimulationRun,
    SimulationScenario,
    VideoUpload,
)
from app.schemas import (
    BenchmarkCreateRequest,
    BenchmarkRunOut,
    SimulationCreateRequest,
    SimulationPairRequest,
    SimulationRunOut,
)
from app.services.benchmarks.runner import (
    get_hardware_info,
    run_near_miss_fixture_benchmark,
    run_object_detection_benchmark,
)
from app.services.reporting.exporter import (
    generate_analysis_csv_report,
    generate_analysis_json_report,
    generate_analysis_pdf_report,
)
from app.services.risk.classifier import compute_exposure_normalized_rate
from app.services.simulation.sumo_runner import (
    compute_simulated_reduction_pct,
    execute_sumo_scenario,
    locate_sumo_tools,
)

router = APIRouter(tags=["Intelligence, Digital Twin & Reports"])


def _build_recommendations(
    events: list[NearMissEvent],
    analyses: list[AnalysisJob],
) -> list[dict[str, Any]]:
    """Generate transparent rule-based, evidence-linked recommendations."""
    if not analyses:
        return [
            {
                "id": "no-analysis",
                "title": "Evidence insufficient for site recommendations",
                "rationale": "Upload and process authorized road footage before generating site-specific safety recommendations.",
                "evidence_summary": "0 completed video analyses in database.",
                "severity": "info",
            }
        ]

    recs: list[dict[str, Any]] = []
    confirmed_or_cand = [e for e in events if e.review_status != "rejected"]
    ped_conflicts = [e for e in confirmed_or_cand if "pedestrian" in (e.class_a, e.class_b)]
    moto_conflicts = [e for e in confirmed_or_cand if "motorcycle" in (e.class_a, e.class_b)]
    high_speed_events = [e for e in confirmed_or_cand if e.max_speed_kmh is not None and e.max_speed_kmh >= 40.0]

    if len(ped_conflicts) >= 1:
        recs.append(
            {
                "id": "ped-crossing-audit",
                "title": "Pedestrian crossing safety audit recommended",
                "rationale": (
                    "Observed pedestrian-involved conflict events indicate potential exposure at crossing points. "
                    "Qualified road safety engineers should evaluate visibility, markings, and refuge protection."
                ),
                "evidence_summary": f"{len(ped_conflicts)} non-rejected pedestrian near-miss event(s) across {len(analyses)} analysis job(s).",
                "severity": "high" if len(ped_conflicts) >= 2 else "moderate",
            }
        )

    if len(moto_conflicts) >= 1:
        recs.append(
            {
                "id": "vru-two-wheeler-conflict",
                "title": "Two-wheeler interaction review recommended",
                "rationale": (
                    "Motorcycle conflicts with pedestrians or other vehicles suggest reviewing approach sightlines, "
                    "turning channelization, and mixed-traffic separation."
                ),
                "evidence_summary": f"{len(moto_conflicts)} non-rejected motorcycle interaction event(s) logged.",
                "severity": "moderate",
            }
        )

    if len(high_speed_events) >= 1:
        max_spd = max(e.max_speed_kmh for e in high_speed_events if e.max_speed_kmh is not None)
        recs.append(
            {
                "id": "speed-management-assessment",
                "title": "Speed-management feasibility assessment warranted",
                "rationale": (
                    "Calibrated ground-plane speed estimates during conflict interactions exceeded 40 km/h; "
                    "engineers may test lower approach speeds in the SUMO Safety Digital Twin prior to field trials."
                ),
                "evidence_summary": f"{len(high_speed_events)} calibrated event(s) >= 40 km/h (peak {max_spd:.1f} km/h).",
                "severity": "high",
            }
        )

    if not recs:
        recs.append(
            {
                "id": "no-critical-pattern",
                "title": "No recurring high-risk pattern established from current evidence",
                "rationale": (
                    "Current analyzed clips show low or zero non-rejected conflict counts. "
                    "Collect longer peak-hour observations before proposing physical road changes."
                ),
                "evidence_summary": f"{len(confirmed_or_cand)} non-rejected event(s) across {len(analyses)} analysis job(s).",
                "severity": "low",
            }
        )
    return recs


@router.get("/api/dashboard/summary")
def get_dashboard_summary(db: Session = Depends(get_db)) -> dict[str, Any]:
    completed_analyses = db.query(AnalysisJob).filter(AnalysisJob.status == "completed").all()
    videos = db.query(VideoUpload).all()
    video_map = {v.id: v for v in videos}
    events = db.query(NearMissEvent).all()
    sim_runs = (
        db.query(SimulationRun)
        .filter(SimulationRun.status == "completed")
        .order_by(SimulationRun.executed_at.desc())
        .limit(10)
        .all()
    )
    benchmarks = db.query(BenchmarkRun).order_by(BenchmarkRun.created_at.desc()).limit(6).all()

    total_duration = 0.0
    total_detections = 0
    class_totals: dict[str, int] = {}
    total_relevant_interactions = 0
    for job in completed_analyses:
        v = video_map.get(job.video_id)
        if v:
            total_duration += float(v.duration_seconds or 0.0)
        total_detections += int((job.detection_counts or {}).get("total_detections", 0))
        for cls_name, cnt in (job.class_distribution or {}).items():
            class_totals[cls_name] = class_totals.get(cls_name, 0) + int(cnt)
        total_relevant_interactions += int(job.relevant_interactions_count or 0)

    confirmed = [e for e in events if e.review_status == "confirmed"]
    unreviewed = [e for e in events if e.review_status == "unreviewed"]
    rejected = [e for e in events if e.review_status == "rejected"]
    uncertain = [e for e in events if e.review_status == "uncertain"]
    confirmed_severe = [e for e in confirmed if (e.corrected_risk_level or e.risk_level) == "High"]

    severe_rate = compute_exposure_normalized_rate(len(confirmed_severe), total_relevant_interactions)

    zone_counts: dict[str, int] = {}
    for e in events:
        if e.review_status != "rejected":
            zone_counts[e.zone_name] = zone_counts.get(e.zone_name, 0) + 1

    scenario_map = {s.id: s for s in db.query(SimulationScenario).all()}
    sim_summaries = [
        {
            "id": r.id,
            "scenario_name": scenario_map[r.scenario_id].name if r.scenario_id in scenario_map else "Scenario",
            "scenario_type": scenario_map[r.scenario_id].scenario_type if r.scenario_id in scenario_map else "unknown",
            "random_seed": r.random_seed,
            "severe_conflicts": r.severe_conflicts,
            "conflict_rate_per_1000": r.conflict_rate_per_1000,
            "reduction_vs_baseline_pct": r.reduction_vs_baseline_pct,
            "executed_at": r.executed_at,
        }
        for r in sim_runs
    ]

    return {
        "total_analyses_completed": len(completed_analyses),
        "total_videos_uploaded": len(videos),
        "processed_video_duration_sec": round(total_duration, 2),
        "total_detections": total_detections,
        "class_distribution": class_totals,
        "total_relevant_interactions": total_relevant_interactions,
        "near_miss_candidates": len(events),
        "confirmed_conflicts": len(confirmed),
        "unreviewed_events": len(unreviewed),
        "rejected_events": len(rejected),
        "uncertain_events": len(uncertain),
        "confirmed_severe_rate_per_1000": severe_rate,
        "identified_risk_zones": [{"zone": k, "count": v} for k, v in sorted(zone_counts.items(), key=lambda x: -x[1])],
        "latest_simulations": sim_summaries,
        "latest_benchmarks": [
            {
                "id": b.id,
                "benchmark_type": b.benchmark_type,
                "name": b.name,
                "metrics": b.metrics,
                "created_at": b.created_at,
            }
            for b in benchmarks
        ],
        "recommendations": _build_recommendations(events, completed_analyses),
        "disclaimer": (
            "Advisory road safety research prototype. Final engineering decisions belong to qualified road safety engineers."
        ),
    }


@router.get("/api/hotspots")
def get_hotspots(
    camera_identifier: Optional[str] = None,
    analysis_id: Optional[str] = None,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q_analyses = db.query(AnalysisJob).filter(AnalysisJob.status == "completed")
    if analysis_id:
        q_analyses = q_analyses.filter(AnalysisJob.id == analysis_id)

    analyses = q_analyses.all()
    videos = db.query(VideoUpload).all()
    video_by_id = {v.id: v for v in videos}

    if camera_identifier:
        analyses = [a for a in analyses if video_by_id.get(a.video_id) and video_by_id[a.video_id].camera_identifier == camera_identifier]

    analysis_ids = [a.id for a in analyses]
    events = (
        db.query(NearMissEvent).filter(NearMissEvent.analysis_id.in_(analysis_ids)).all()
        if analysis_ids
        else []
    )
    non_rejected = [e for e in events if e.review_status != "rejected"]
    confirmed_severe = [
        e for e in events if e.review_status == "confirmed" and (e.corrected_risk_level or e.risk_level) == "High"
    ]
    total_interactions = sum(int(a.relevant_interactions_count or 0) for a in analyses)
    severe_rate = compute_exposure_normalized_rate(len(confirmed_severe), total_interactions)

    risk_dist = {"High": 0, "Moderate": 0, "Low": 0, "Insufficient evidence": 0}
    category_dist: dict[str, int] = {}
    zone_summary: dict[str, dict[str, int]] = {}
    image_points: list[dict[str, Any]] = []
    time_buckets: dict[int, int] = {}

    for ev in non_rejected:
        eff_risk = ev.corrected_risk_level or ev.risk_level
        risk_dist[eff_risk] = risk_dist.get(eff_risk, 0) + 1
        category_dist[ev.interaction_category] = category_dist.get(ev.interaction_category, 0) + 1

        zs = zone_summary.setdefault(ev.zone_name, {"total": 0, "high": 0, "confirmed": 0})
        zs["total"] += 1
        if eff_risk == "High":
            zs["high"] += 1
        if ev.review_status == "confirmed":
            zs["confirmed"] += 1

        if ev.center_image_x is not None and ev.center_image_y is not None:
            v = video_by_id.get(next((a.video_id for a in analyses if a.id == ev.analysis_id), ""))
            w = v.width if v and v.width > 0 else 1280
            h = v.height if v and v.height > 0 else 720
            image_points.append(
                {
                    "event_id": ev.id,
                    "x_norm": round(ev.center_image_x / w, 4),
                    "y_norm": round(ev.center_image_y / h, 4),
                    "risk_level": eff_risk,
                    "review_status": ev.review_status,
                    "category": ev.interaction_category,
                }
            )

        bucket = int(ev.timestamp_sec // 5) * 5
        time_buckets[bucket] = time_buckets.get(bucket, 0) + 1

    # Geographic markers ONLY for sites with explicit, verified coordinates
    sites = (
        db.query(RoadSite)
        .filter(
            RoadSite.coordinates_verified.is_(True),
            RoadSite.latitude.is_not(None),
            RoadSite.longitude.is_not(None),
        )
        .all()
    )
    geo_markers = [
        {
            "site_id": s.id,
            "name": s.name,
            "city": s.city,
            "latitude": s.latitude,
            "longitude": s.longitude,
            "coordinates_verified": s.coordinates_verified,
        }
        for s in sites
    ]

    cameras = sorted({v.camera_identifier for v in videos})
    return {
        "cameras": cameras,
        "analyses_count": len(analyses),
        "total_relevant_interactions": total_interactions,
        "confirmed_severe_conflicts": len(confirmed_severe),
        "severe_conflict_rate_per_1000": severe_rate,
        "rate_status": "computed" if severe_rate is not None else "Insufficient data",
        "risk_distribution": risk_dist,
        "interaction_categories": category_dist,
        "zone_summary": [{"zone_name": k, **v} for k, v in zone_summary.items()],
        "time_trends": [{"bucket_sec": k, "events": v} for k, v in sorted(time_buckets.items())],
        "image_space_points": image_points,
        "geographic_sites": geo_markers,
        "geo_note": (
            "Showing only sites with explicitly supplied and verified GPS coordinates. "
            "Image-space pixel hotspots are never converted into synthetic GPS locations."
        ),
    }


def _enrich_sim_run(run: SimulationRun, scenario: SimulationScenario) -> SimulationRunOut:
    return SimulationRunOut(
        id=run.id,
        scenario_id=run.scenario_id,
        scenario_name=scenario.name,
        scenario_type=scenario.scenario_type,
        baseline_run_id=run.baseline_run_id,
        random_seed=run.random_seed,
        status=run.status,
        total_vehicles=run.total_vehicles,
        total_pedestrians=run.total_pedestrians,
        relevant_interactions=run.relevant_interactions,
        severe_conflicts=run.severe_conflicts,
        moderate_conflicts=run.moderate_conflicts,
        conflict_rate_per_1000=run.conflict_rate_per_1000,
        mean_ttc_sec=run.mean_ttc_sec,
        mean_pet_sec=run.mean_pet_sec,
        avg_travel_time_sec=run.avg_travel_time_sec,
        avg_delay_sec=run.avg_delay_sec,
        reduction_vs_baseline_pct=run.reduction_vs_baseline_pct,
        trajectory_sample=run.trajectory_sample,
        error_message=run.error_message,
        executed_at=run.executed_at,
    )


@router.post("/api/simulations", response_model=SimulationRunOut, status_code=status.HTTP_201_CREATED)
def create_and_run_simulation(
    payload: SimulationCreateRequest,
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_reviewer),
) -> SimulationRunOut:
    sumo_info = locate_sumo_tools()
    if not sumo_info["available"] or not sumo_info["traci_available"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"SUMO/TraCI unavailable: {sumo_info['details']} {sumo_info.get('setup_hint') or ''}".strip(),
        )

    protection_label = {
        "baseline": "unprotected_zebra",
        "speed_management": "speed_limit_30kmh",
        "crossing_protection": "signalized_crossing_refuge",
    }[payload.scenario_type]

    scenario = SimulationScenario(
        name=payload.name,
        scenario_type=payload.scenario_type,
        description=(
            f"Illustrative simulated example intersection ({payload.scenario_type}, {payload.approach_speed_kmh:.0f} km/h). "
            "Not calibrated to a physical site unless field-validated."
        ),
        is_calibrated_site=False,
        approach_speed_kmh=payload.approach_speed_kmh,
        vehicle_demand_vph=payload.vehicle_demand_vph,
        motorcycle_share=payload.motorcycle_share,
        pedestrian_demand_pph=payload.pedestrian_demand_pph,
        crossing_protection_type=protection_label,
        config_params={"duration_sec": payload.duration_sec},
    )
    db.add(scenario)
    db.flush()

    run = SimulationRun(
        scenario_id=scenario.id,
        baseline_run_id=payload.baseline_run_id,
        random_seed=payload.random_seed,
        status="running",
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    try:
        out = execute_sumo_scenario(
            run_id=run.id,
            scenario_type=payload.scenario_type,
            approach_speed_kmh=payload.approach_speed_kmh,
            vehicle_demand_vph=payload.vehicle_demand_vph,
            motorcycle_share=payload.motorcycle_share,
            pedestrian_demand_pph=payload.pedestrian_demand_pph,
            random_seed=payload.random_seed,
            duration_sec=payload.duration_sec,
        )
        run.status = "completed"
        run.sumocfg_path = out.sumocfg_path
        run.total_vehicles = out.total_vehicles
        run.total_pedestrians = out.total_pedestrians
        run.relevant_interactions = out.relevant_interactions
        run.severe_conflicts = out.severe_conflicts
        run.moderate_conflicts = out.moderate_conflicts
        run.conflict_rate_per_1000 = out.conflict_rate_per_1000
        run.mean_ttc_sec = out.mean_ttc_sec
        run.mean_pet_sec = out.mean_pet_sec
        run.avg_travel_time_sec = out.avg_travel_time_sec
        run.avg_delay_sec = out.avg_delay_sec
        run.trajectory_sample = out.trajectory_sample

        if payload.baseline_run_id:
            base = db.get(SimulationRun, payload.baseline_run_id)
            if base:
                run.reduction_vs_baseline_pct = compute_simulated_reduction_pct(
                    base.conflict_rate_per_1000, run.conflict_rate_per_1000
                )
        db.commit()
        db.refresh(run)
    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=500, detail=f"SUMO execution failed: {exc}") from exc

    return _enrich_sim_run(run, scenario)


@router.post("/api/simulations/compare-pair")
def run_matched_simulation_comparison(
    payload: SimulationPairRequest,
    db: Session = Depends(get_db),
    reviewer: dict = Depends(get_current_reviewer),
) -> dict[str, Any]:
    """Run matched baseline vs speed management (and optional crossing protection) across seeds."""
    results: list[SimulationRunOut] = []
    for seed in payload.seeds:
        base_run = create_and_run_simulation(
            SimulationCreateRequest(
                name=f"Scenario A: Baseline ({payload.approach_speed_baseline_kmh:.0f} km/h, seed {seed})",
                scenario_type="baseline",
                approach_speed_kmh=payload.approach_speed_baseline_kmh,
                vehicle_demand_vph=payload.vehicle_demand_vph,
                motorcycle_share=payload.motorcycle_share,
                pedestrian_demand_pph=payload.pedestrian_demand_pph,
                random_seed=seed,
                duration_sec=payload.duration_sec,
            ),
            db=db,
            _=reviewer,
        )
        results.append(base_run)

        speed_run = create_and_run_simulation(
            SimulationCreateRequest(
                name=f"Scenario B: Speed Management ({payload.approach_speed_intervention_kmh:.0f} km/h, seed {seed})",
                scenario_type="speed_management",
                approach_speed_kmh=payload.approach_speed_intervention_kmh,
                vehicle_demand_vph=payload.vehicle_demand_vph,
                motorcycle_share=payload.motorcycle_share,
                pedestrian_demand_pph=payload.pedestrian_demand_pph,
                random_seed=seed,
                duration_sec=payload.duration_sec,
                baseline_run_id=base_run.id,
            ),
            db=db,
            _=reviewer,
        )
        results.append(speed_run)

        if payload.include_crossing_protection:
            cross_run = create_and_run_simulation(
                SimulationCreateRequest(
                    name=f"Scenario C: Crossing Protection (Signal + {payload.approach_speed_intervention_kmh:.0f} km/h, seed {seed})",
                    scenario_type="crossing_protection",
                    approach_speed_kmh=payload.approach_speed_intervention_kmh,
                    vehicle_demand_vph=payload.vehicle_demand_vph,
                    motorcycle_share=payload.motorcycle_share,
                    pedestrian_demand_pph=payload.pedestrian_demand_pph,
                    random_seed=seed,
                    duration_sec=payload.duration_sec,
                    baseline_run_id=base_run.id,
                ),
                db=db,
                _=reviewer,
            )
            results.append(cross_run)

    return {
        "runs": [r.model_dump() for r in results],
        "disclaimer": (
            "Illustrative SUMO Digital Twin comparison with matched demand and random seeds. "
            "Simulated conflict-rate changes are proxy estimates and NOT measured real-world crash reductions."
        ),
    }


@router.get("/api/simulations/compare")
def compare_simulations(db: Session = Depends(get_db)) -> dict[str, Any]:
    runs = db.query(SimulationRun).order_by(SimulationRun.executed_at.desc()).limit(30).all()
    scenarios = {s.id: s for s in db.query(SimulationScenario).all()}
    enriched = [_enrich_sim_run(r, scenarios[r.scenario_id]).model_dump() for r in runs if r.scenario_id in scenarios]
    return {
        "runs": enriched,
        "disclaimer": "All figures come from executed Eclipse SUMO + TraCI runs on an illustrative example network.",
    }


@router.get("/api/simulations", response_model=list[SimulationRunOut])
def list_simulations(db: Session = Depends(get_db)) -> list[SimulationRunOut]:
    runs = db.query(SimulationRun).order_by(SimulationRun.executed_at.desc()).all()
    scenarios = {s.id: s for s in db.query(SimulationScenario).all()}
    return [_enrich_sim_run(r, scenarios[r.scenario_id]) for r in runs if r.scenario_id in scenarios]


@router.get("/api/simulations/{run_id}", response_model=SimulationRunOut)
def get_simulation(run_id: str, db: Session = Depends(get_db)) -> SimulationRunOut:
    run = db.get(SimulationRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Simulation run not found.")
    scenario = db.get(SimulationScenario, run.scenario_id)
    if not scenario:
        raise HTTPException(status_code=404, detail="Simulation scenario not found.")
    return _enrich_sim_run(run, scenario)


@router.post("/api/benchmarks", response_model=BenchmarkRunOut, status_code=status.HTTP_201_CREATED)
def run_benchmark(
    payload: BenchmarkCreateRequest,
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_reviewer),
) -> BenchmarkRun:
    hw = get_hardware_info()

    if payload.benchmark_type == "near_miss_fixtures":
        metrics = run_near_miss_fixture_benchmark()
        b = BenchmarkRun(
            benchmark_type="near_miss_fixtures",
            name="Near-Miss Trajectory Fixture Evaluation",
            model_name="TTC/PET Deterministic Engine",
            dataset_label="Deterministic Mathematical Trajectory Fixtures (n=6)",
            metrics=metrics,
            hardware_info=hw,
            notes=metrics.get("caveat"),
        )
    elif payload.benchmark_type == "object_detection":
        try:
            metrics = run_object_detection_benchmark(payload.confidence_threshold)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"Detection benchmark failed: {exc}") from exc
        b = BenchmarkRun(
            benchmark_type="object_detection",
            name="YOLOv8n Road-User Detection Evaluation",
            model_name=metrics.get("model_name", "yolov8n"),
            confidence_threshold=payload.confidence_threshold,
            dataset_label="Annotated Sample Fixtures (sample_data/annotations)",
            metrics=metrics,
            hardware_info=hw,
            notes=metrics.get("limitations"),
        )
    elif payload.benchmark_type == "processing_performance":
        q = db.query(AnalysisJob).filter(AnalysisJob.status == "completed")
        if payload.video_id:
            q = q.filter(AnalysisJob.video_id == payload.video_id)
        jobs = q.order_by(AnalysisJob.completed_at.desc()).limit(10).all()
        if not jobs:
            raise HTTPException(
                status_code=400,
                detail="No completed analysis jobs available yet to measure actual processing performance.",
            )
        avg_fps = round(sum(j.processing_fps or 0.0 for j in jobs) / len(jobs), 2)
        total_frames = sum(j.processed_frames for j in jobs)
        total_elapsed = round(sum(j.elapsed_seconds or 0.0 for j in jobs), 2)
        metrics = {
            "jobs_measured": len(jobs),
            "total_frames_processed": total_frames,
            "total_wall_clock_sec": total_elapsed,
            "mean_processing_fps": avg_fps,
            "latest_job_id": jobs[0].id,
            "latest_model": f"{jobs[0].model_name} ({jobs[0].model_version})",
        }
        b = BenchmarkRun(
            benchmark_type="processing_performance",
            name="Measured Video Pipeline Throughput",
            model_name=jobs[0].model_name,
            confidence_threshold=jobs[0].confidence_threshold,
            dataset_label=f"Executed Analysis Jobs (n={len(jobs)})",
            metrics=metrics,
            hardware_info=hw,
            notes="Actual wall-clock FPS measured on local hardware.",
        )
    else:  # simulation_comparison
        runs = (
            db.query(SimulationRun)
            .filter(SimulationRun.status == "completed", SimulationRun.baseline_run_id.is_not(None))
            .order_by(SimulationRun.executed_at.desc())
            .limit(10)
            .all()
        )
        if not runs:
            raise HTTPException(
                status_code=400,
                detail="No completed baseline-vs-intervention SUMO runs available yet.",
            )
        reductions = [r.reduction_vs_baseline_pct for r in runs if r.reduction_vs_baseline_pct is not None]
        metrics = {
            "interventions_compared": len(runs),
            "reductions_pct": reductions,
            "mean_reduction_pct": round(sum(reductions) / len(reductions), 2) if reductions else None,
            "target_reduction_pct": 20.0,
            "target_met": bool(reductions and max(reductions) >= 20.0),
            "caveat": "Proxy simulation comparison across matched SUMO seeds; not field-validated crash reduction.",
        }
        b = BenchmarkRun(
            benchmark_type="simulation_comparison",
            name="SUMO Intervention Comparison Summary",
            model_name="Eclipse SUMO + TraCI",
            dataset_label=f"Matched Simulation Runs (n={len(runs)})",
            metrics=metrics,
            hardware_info=hw,
            notes=metrics["caveat"],
        )

    db.add(b)
    db.commit()
    db.refresh(b)
    return b


@router.get("/api/benchmarks", response_model=list[BenchmarkRunOut])
def list_benchmarks(db: Session = Depends(get_db)) -> list[BenchmarkRun]:
    return db.query(BenchmarkRun).order_by(BenchmarkRun.created_at.desc()).all()


@router.get("/api/reports/{analysis_id}")
def export_report(
    analysis_id: str,
    format: str = Query(default="pdf", pattern="^(pdf|csv|json)$"),
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_reviewer),
):
    job = db.get(AnalysisJob, analysis_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analysis job not found.")
    video = db.get(VideoUpload, job.video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video record not found.")

    events = (
        db.query(NearMissEvent)
        .filter(NearMissEvent.analysis_id == analysis_id)
        .order_by(NearMissEvent.timestamp_sec.asc())
        .all()
    )
    sim_runs = db.query(SimulationRun).filter(SimulationRun.status == "completed").limit(5).all()
    recs = _build_recommendations(events, [job])

    if format == "json":
        path = generate_analysis_json_report(job, video, events, sim_runs)
        media = "application/json"
    elif format == "csv":
        path = generate_analysis_csv_report(job, events)
        media = "text/csv"
    else:
        path = generate_analysis_pdf_report(job, video, events, recs)
        media = "application/pdf"

    db.add(
        GeneratedReport(
            analysis_id=job.id,
            report_type=format,
            file_path=str(path),
            redacted_faces_plates=False,
            notes="Best-effort face blur applied on saved evidence frames only; complete anonymization not claimed.",
        )
    )
    db.commit()

    return FileResponse(str(path), media_type=media, filename=path.name)
