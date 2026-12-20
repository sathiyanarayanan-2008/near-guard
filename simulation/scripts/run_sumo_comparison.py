"""Standalone CLI runner to compare SUMO baseline vs. safety interventions via TraCI."""

import argparse
import json
from pathlib import Path
import sys
import uuid

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.services.simulation.sumo_runner import (  # noqa: E402
    compute_simulated_reduction_pct,
    execute_sumo_scenario,
    locate_sumo_tools,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run NearGuard SUMO Digital Twin comparison.")
    parser.add_argument("--baseline-speed", type=float, default=50.0)
    parser.add_argument("--intervention-speed", type=float, default=30.0)
    parser.add_argument("--vehicle-demand", type=int, default=420)
    parser.add_argument("--moto-share", type=float, default=0.35)
    parser.add_argument("--ped-demand", type=int, default=180)
    parser.add_argument("--duration", type=int, default=120)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    info = locate_sumo_tools()
    if not info["available"] or not info["traci_available"]:
        print(f"[error] SUMO/TraCI unavailable: {info['details']}", file=sys.stderr)
        return 1

    batch = uuid.uuid4().hex[:8]
    baseline = execute_sumo_scenario(
        run_id=f"cli_{batch}_base",
        scenario_type="baseline",
        approach_speed_kmh=args.baseline_speed,
        vehicle_demand_vph=args.vehicle_demand,
        motorcycle_share=args.moto_share,
        pedestrian_demand_pph=args.ped_demand,
        random_seed=args.seed,
        duration_sec=args.duration,
    )
    speed_mgmt = execute_sumo_scenario(
        run_id=f"cli_{batch}_speed",
        scenario_type="speed_management",
        approach_speed_kmh=args.intervention_speed,
        vehicle_demand_vph=args.vehicle_demand,
        motorcycle_share=args.moto_share,
        pedestrian_demand_pph=args.ped_demand,
        random_seed=args.seed,
        duration_sec=args.duration,
    )
    crossing = execute_sumo_scenario(
        run_id=f"cli_{batch}_crossing",
        scenario_type="crossing_protection",
        approach_speed_kmh=args.intervention_speed,
        vehicle_demand_vph=args.vehicle_demand,
        motorcycle_share=args.moto_share,
        pedestrian_demand_pph=args.ped_demand,
        random_seed=args.seed,
        duration_sec=args.duration,
    )

    summary = {
        "baseline": {
            "conflict_rate_per_1000": baseline.conflict_rate_per_1000,
            "severe_conflicts": baseline.severe_conflicts,
            "avg_delay_sec": baseline.avg_delay_sec,
        },
        "speed_management": {
            "conflict_rate_per_1000": speed_mgmt.conflict_rate_per_1000,
            "severe_conflicts": speed_mgmt.severe_conflicts,
            "avg_delay_sec": speed_mgmt.avg_delay_sec,
            "simulated_reduction_pct": compute_simulated_reduction_pct(
                baseline.conflict_rate_per_1000, speed_mgmt.conflict_rate_per_1000
            ),
        },
        "crossing_protection": {
            "conflict_rate_per_1000": crossing.conflict_rate_per_1000,
            "severe_conflicts": crossing.severe_conflicts,
            "avg_delay_sec": crossing.avg_delay_sec,
            "simulated_reduction_pct": compute_simulated_reduction_pct(
                baseline.conflict_rate_per_1000, crossing.conflict_rate_per_1000
            ),
        },
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
