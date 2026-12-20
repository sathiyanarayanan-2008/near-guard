"""Eclipse SUMO & TraCI Safety Digital Twin runner."""

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any, Optional
import xml.etree.ElementTree as ET

import numpy as np

from app.core.config import get_settings
from app.services.conflicts.near_miss import (
    ZoneOccupancy,
    classify_interaction_pair,
    compute_ttc,
    compute_zone_pet,
)


def locate_sumo_tools() -> dict[str, Any]:
    """Locate SUMO_HOME, sumo binary, and netconvert binary without faking availability."""
    settings = get_settings()
    candidates: list[Path] = []
    if settings.sumo_home:
        candidates.append(Path(settings.sumo_home))
    if os.environ.get("SUMO_HOME"):
        candidates.append(Path(os.environ["SUMO_HOME"]))

    # Check eclipse-sumo pip package
    try:
        import sumo as eclipse_sumo_pkg  # type: ignore

        if hasattr(eclipse_sumo_pkg, "SUMO_HOME"):
            candidates.append(Path(eclipse_sumo_pkg.SUMO_HOME))
        candidates.append(Path(eclipse_sumo_pkg.__file__).resolve().parent)
    except Exception:
        pass

    # Check standard Windows / Linux install paths
    candidates.extend(
        [
            Path(r"C:\Program Files (x86)\Eclipse\Sumo"),
            Path(r"C:\Program Files\Eclipse\Sumo"),
            Path("/usr/share/sumo"),
        ]
    )

    sumo_bin = shutil.which("sumo")
    netconvert_bin = shutil.which("netconvert")
    found_home: Optional[Path] = None

    for cand in candidates:
        bin_dir = cand / "bin"
        s_exe = bin_dir / ("sumo.exe" if sys.platform.startswith("win") else "sumo")
        n_exe = bin_dir / ("netconvert.exe" if sys.platform.startswith("win") else "netconvert")
        if s_exe.exists() and n_exe.exists():
            found_home = cand
            sumo_bin = str(s_exe)
            netconvert_bin = str(n_exe)
            break

    traci_available = False
    traci_version: Optional[str] = None
    try:
        import traci  # type: ignore

        traci_available = True
        traci_version = getattr(traci, "__version__", "installed")
    except Exception:
        pass

    if not sumo_bin or not netconvert_bin:
        return {
            "available": False,
            "traci_available": traci_available,
            "traci_version": traci_version,
            "sumo_home": str(found_home) if found_home else None,
            "sumo_bin": sumo_bin,
            "netconvert_bin": netconvert_bin,
            "version": None,
            "details": "Eclipse SUMO binaries (sumo, netconvert) not found on PATH or SUMO_HOME.",
            "setup_hint": "Install `eclipse-sumo` via pip or install Eclipse SUMO and set SUMO_HOME.",
        }

    try:
        proc = subprocess.run([sumo_bin, "--version"], capture_output=True, text=True, timeout=10)
        ver_line = (proc.stdout or proc.stderr).splitlines()[0] if (proc.stdout or proc.stderr) else "SUMO available"
    except Exception as exc:
        return {
            "available": False,
            "traci_available": traci_available,
            "traci_version": traci_version,
            "sumo_home": str(found_home) if found_home else None,
            "sumo_bin": sumo_bin,
            "netconvert_bin": netconvert_bin,
            "version": None,
            "details": f"Failed to execute SUMO binary: {exc}",
            "setup_hint": "Verify Eclipse SUMO installation and permissions.",
        }

    return {
        "available": True,
        "traci_available": traci_available,
        "traci_version": traci_version,
        "sumo_home": str(found_home) if found_home else None,
        "sumo_bin": sumo_bin,
        "netconvert_bin": netconvert_bin,
        "version": ver_line.strip(),
        "details": f"{ver_line.strip()} ready.",
        "setup_hint": None,
    }


@dataclass
class SumoRunOutput:
    sumocfg_path: str
    total_vehicles: int
    total_pedestrians: int
    relevant_interactions: int
    severe_conflicts: int
    moderate_conflicts: int
    conflict_rate_per_1000: Optional[float]
    mean_ttc_sec: Optional[float]
    mean_pet_sec: Optional[float]
    avg_travel_time_sec: Optional[float]
    avg_delay_sec: Optional[float]
    trajectory_sample: list[dict[str, Any]]


def _write_network_files(
    work_dir: Path,
    netconvert_bin: str,
    approach_speed_kmh: float,
    scenario_type: str,
) -> Path:
    """Build a 4-leg urban intersection with pedestrian crosswalks using netconvert."""
    speed_mps = round(approach_speed_kmh / 3.6, 2)
    crossing_speed_mps = round(min(speed_mps, 20.0 / 3.6), 2) if scenario_type == "crossing_protection" else speed_mps
    center_node_type = "traffic_light" if scenario_type == "crossing_protection" else "priority"

    nod_xml = f"""<nodes>
    <node id="C" x="0.0" y="0.0" type="{center_node_type}"/>
    <node id="N" x="0.0" y="120.0" type="priority"/>
    <node id="S" x="0.0" y="-120.0" type="priority"/>
    <node id="E" x="120.0" y="0.0" type="priority"/>
    <node id="W" x="-120.0" y="0.0" type="priority"/>
</nodes>
"""
    # Note: pedestrians use sidewalk lanes (allow="pedestrian") while vehicles use inner lane (disallow="pedestrian")
    edg_xml = f"""<edges>
    <edge id="W2C" from="W" to="C" numLanes="2" speed="{speed_mps}">
        <lane index="0" allow="pedestrian" width="2.2"/>
        <lane index="1" disallow="pedestrian" speed="{speed_mps}"/>
    </edge>
    <edge id="C2E" from="C" to="E" numLanes="2" speed="{speed_mps}">
        <lane index="0" allow="pedestrian" width="2.2"/>
        <lane index="1" disallow="pedestrian" speed="{speed_mps}"/>
    </edge>
    <edge id="E2C" from="E" to="C" numLanes="2" speed="{speed_mps}">
        <lane index="0" allow="pedestrian" width="2.2"/>
        <lane index="1" disallow="pedestrian" speed="{speed_mps}"/>
    </edge>
    <edge id="C2W" from="C" to="W" numLanes="2" speed="{speed_mps}">
        <lane index="0" allow="pedestrian" width="2.2"/>
        <lane index="1" disallow="pedestrian" speed="{speed_mps}"/>
    </edge>
    <edge id="S2C" from="S" to="C" numLanes="2" speed="{crossing_speed_mps}">
        <lane index="0" allow="pedestrian" width="2.2"/>
        <lane index="1" disallow="pedestrian" speed="{crossing_speed_mps}"/>
    </edge>
    <edge id="C2N" from="C" to="N" numLanes="2" speed="{crossing_speed_mps}">
        <lane index="0" allow="pedestrian" width="2.2"/>
        <lane index="1" disallow="pedestrian" speed="{crossing_speed_mps}"/>
    </edge>
    <edge id="N2C" from="N" to="C" numLanes="2" speed="{crossing_speed_mps}">
        <lane index="0" allow="pedestrian" width="2.2"/>
        <lane index="1" disallow="pedestrian" speed="{crossing_speed_mps}"/>
    </edge>
    <edge id="C2S" from="C" to="S" numLanes="2" speed="{crossing_speed_mps}">
        <lane index="0" allow="pedestrian" width="2.2"/>
        <lane index="1" disallow="pedestrian" speed="{crossing_speed_mps}"/>
    </edge>
</edges>
"""
    con_xml = """<connections>
    <crossing node="C" edges="S2C C2S" priority="true" width="3.5"/>
    <crossing node="C" edges="N2C C2N" priority="true" width="3.5"/>
    <crossing node="C" edges="W2C C2W" priority="true" width="3.5"/>
    <crossing node="C" edges="E2C C2E" priority="true" width="3.5"/>
</connections>
"""
    (work_dir / "intersection.nod.xml").write_text(nod_xml, encoding="utf-8")
    (work_dir / "intersection.edg.xml").write_text(edg_xml, encoding="utf-8")
    (work_dir / "intersection.con.xml").write_text(con_xml, encoding="utf-8")

    net_path = work_dir / "intersection.net.xml"
    cmd = [
        netconvert_bin,
        "--node-files",
        str(work_dir / "intersection.nod.xml"),
        "--edge-files",
        str(work_dir / "intersection.edg.xml"),
        "--connection-files",
        str(work_dir / "intersection.con.xml"),
        "--offset.disable-normalization",
        "--output-file",
        str(net_path),
        "--no-warnings",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if proc.returncode != 0 or not net_path.exists():
        raise RuntimeError(f"SUMO netconvert failed: {proc.stderr or proc.stdout}")
    return net_path


def _write_routes_and_config(
    work_dir: Path,
    net_path: Path,
    approach_speed_kmh: float,
    vehicle_demand_vph: int,
    motorcycle_share: float,
    pedestrian_demand_pph: int,
    duration_sec: int,
    random_seed: int,
    scenario_type: str,
) -> Path:
    max_speed = round(approach_speed_kmh / 3.6, 2)
    # In baseline mode, slightly assertive impatience yields realistic unprotected-crossing conflicts
    impatience = "0.35" if scenario_type == "baseline" else "0.10"
    car_vph = max(10, int(round(vehicle_demand_vph * (1.0 - motorcycle_share))))
    moto_vph = max(5, int(round(vehicle_demand_vph * motorcycle_share)))
    # Distribute across 4 directional through/turning flows
    car_each = max(5, car_vph // 4)
    moto_each = max(2, moto_vph // 4)
    ped_each = max(5, pedestrian_demand_pph // 2)

    rou_xml = f"""<routes>
    <vType id="passenger_car" vClass="passenger" accel="2.6" decel="4.5" length="4.5" maxSpeed="{max_speed}" sigma="0.5" impatience="{impatience}" color="0.22,0.74,0.97"/>
    <vType id="motorcycle" vClass="motorcycle" accel="3.4" decel="5.0" length="2.1" width="0.8" maxSpeed="{round(max_speed * 1.05, 2)}" sigma="0.5" impatience="{impatience}" color="0.96,0.62,0.04"/>
    <vType id="pedestrian" vClass="pedestrian" maxSpeed="1.35" width="0.6" length="0.4" color="0.13,0.83,0.73"/>

    <route id="r_we" edges="W2C C2E"/>
    <route id="r_ew" edges="E2C C2W"/>
    <route id="r_sn" edges="S2C C2N"/>
    <route id="r_ns" edges="N2C C2S"/>

    <flow id="car_we" type="passenger_car" route="r_we" begin="0" end="{duration_sec}" vehsPerHour="{car_each}" departLane="1" departSpeed="max"/>
    <flow id="car_ew" type="passenger_car" route="r_ew" begin="0" end="{duration_sec}" vehsPerHour="{car_each}" departLane="1" departSpeed="max"/>
    <flow id="car_sn" type="passenger_car" route="r_sn" begin="0" end="{duration_sec}" vehsPerHour="{car_each}" departLane="1" departSpeed="max"/>
    <flow id="car_ns" type="passenger_car" route="r_ns" begin="0" end="{duration_sec}" vehsPerHour="{car_each}" departLane="1" departSpeed="max"/>

    <personFlow id="ped_ew" type="pedestrian" begin="0" end="{duration_sec}" personsPerHour="{ped_each}">
        <walk edges="S2C C2N"/>
    </personFlow>

    <flow id="moto_we" type="motorcycle" route="r_we" begin="2" end="{duration_sec}" vehsPerHour="{moto_each}" departLane="1" departSpeed="max"/>
    <flow id="moto_ew" type="motorcycle" route="r_ew" begin="2" end="{duration_sec}" vehsPerHour="{moto_each}" departLane="1" departSpeed="max"/>
    <flow id="moto_sn" type="motorcycle" route="r_sn" begin="2" end="{duration_sec}" vehsPerHour="{moto_each}" departLane="1" departSpeed="max"/>
    <flow id="moto_ns" type="motorcycle" route="r_ns" begin="2" end="{duration_sec}" vehsPerHour="{moto_each}" departLane="1" departSpeed="max"/>

    <personFlow id="ped_we" type="pedestrian" begin="3" end="{duration_sec}" personsPerHour="{ped_each}">
        <walk edges="W2C C2E"/>
    </personFlow>
</routes>
"""
    rou_path = work_dir / "intersection.rou.xml"
    rou_path.write_text(rou_xml, encoding="utf-8")

    tripinfo_path = work_dir / "tripinfo.xml"
    sumocfg_xml = f"""<configuration>
    <input>
        <net-file value="{net_path.name}"/>
        <route-files value="{rou_path.name}"/>
    </input>
    <time>
        <begin value="0"/>
        <end value="{duration_sec}"/>
        <step-length value="0.5"/>
    </time>
    <processing>
        <collision.action value="warn"/>
        <time-to-teleport value="-1"/>
    </processing>
    <report>
        <no-step-log value="true"/>
        <tripinfo-output value="{tripinfo_path.name}"/>
    </report>
    <random_number>
        <seed value="{random_seed}"/>
    </random_number>
</configuration>
"""
    cfg_path = work_dir / "simulation.sumocfg"
    cfg_path.write_text(sumocfg_xml, encoding="utf-8")
    return cfg_path


def execute_sumo_scenario(
    run_id: str,
    scenario_type: str,
    approach_speed_kmh: float,
    vehicle_demand_vph: int,
    motorcycle_share: float,
    pedestrian_demand_pph: int,
    random_seed: int,
    duration_sec: int = 300,
) -> SumoRunOutput:
    """Generate SUMO files, execute real SUMO via TraCI, and extract conflict & delay metrics."""
    info = locate_sumo_tools()
    if not info["available"] or not info["traci_available"]:
        raise RuntimeError(
            "Eclipse SUMO or TraCI is unavailable on this host. "
            f"Details: {info['details']} Hint: {info['setup_hint']}"
        )

    if info.get("sumo_home"):
        os.environ["SUMO_HOME"] = info["sumo_home"]

    import traci  # type: ignore

    settings = get_settings()
    work_dir = settings.simulation_path / run_id
    work_dir.mkdir(parents=True, exist_ok=True)

    net_path = _write_network_files(work_dir, info["netconvert_bin"], approach_speed_kmh, scenario_type)
    cfg_path = _write_routes_and_config(
        work_dir=work_dir,
        net_path=net_path,
        approach_speed_kmh=approach_speed_kmh,
        vehicle_demand_vph=vehicle_demand_vph,
        motorcycle_share=motorcycle_share,
        pedestrian_demand_pph=pedestrian_demand_pph,
        duration_sec=duration_sec,
        random_seed=random_seed,
        scenario_type=scenario_type,
    )

    label = f"nearguard_{run_id}"
    sumo_cmd = [info["sumo_bin"], "-c", str(cfg_path), "--start", "--quit-on-end"]

    vehicles_seen: set[str] = set()
    peds_seen: set[str] = set()
    relevant_pairs_seen: set[tuple[str, str]] = set()
    severe_pairs: dict[tuple[str, str], float] = {}
    moderate_pairs: dict[tuple[str, str], float] = {}
    ttc_values: list[float] = []
    pet_values: list[float] = []
    trajectory_sample: list[dict[str, Any]] = []

    # Track central conflict zone occupancy [-14..14, -14..14] for PET
    in_zone_since: dict[tuple[str, str], float] = {}
    zone_occupancies: list[ZoneOccupancy] = []
    id_to_int: dict[str, int] = {}

    def _int_id(s: str) -> int:
        if s not in id_to_int:
            id_to_int[s] = len(id_to_int) + 1
        return id_to_int[s]

    traci.start(sumo_cmd, label=label)
    try:
        step = 0
        while traci.simulation.getMinExpectedNumber() > 0 and step < duration_sec * 2:
            traci.simulationStep()
            sim_t = float(traci.simulation.getTime())
            step += 1

            veh_ids = traci.vehicle.getIDList()
            ped_ids = traci.person.getIDList()

            agents: list[tuple[str, str, tuple[float, float], tuple[float, float]]] = []

            for vid in veh_ids:
                vehicles_seen.add(vid)
                px, py = traci.vehicle.getPosition(vid)
                spd = float(traci.vehicle.getSpeed(vid))
                ang_deg = float(traci.vehicle.getAngle(vid))
                # SUMO angle: 0=North (+y), 90=East (+x)
                rad = np.deg2rad(ang_deg)
                vx = float(spd * np.sin(rad))
                vy = float(spd * np.cos(rad))
                vtype = traci.vehicle.getTypeID(vid)
                cls = "motorcycle" if "moto" in vtype else "car"
                agents.append((vid, cls, (float(px), float(py)), (vx, vy)))

            for pid in ped_ids:
                peds_seen.add(pid)
                px, py = traci.person.getPosition(pid)
                spd = float(traci.person.getSpeed(pid))
                ang_deg = float(traci.person.getAngle(pid))
                rad = np.deg2rad(ang_deg)
                vx = float(spd * np.sin(rad))
                vy = float(spd * np.cos(rad))
                agents.append((pid, "pedestrian", (float(px), float(py)), (vx, vy)))

            # Zone occupancy tracking for central conflict box |x| <= 12, |y| <= 12
            currently_in_zone: set[tuple[str, str]] = set()
            for aid, acls, (ax, ay), _ in agents:
                if abs(ax) <= 12.0 and abs(ay) <= 12.0:
                    key = (aid, acls)
                    currently_in_zone.add(key)
                    if key not in in_zone_since:
                        in_zone_since[key] = sim_t
            exited = [k for k in list(in_zone_since.keys()) if k not in currently_in_zone]
            for k in exited:
                entry_t = in_zone_since.pop(k)
                zone_occupancies.append(
                    ZoneOccupancy(
                        track_id=_int_id(k[0]),
                        class_name=k[1],
                        entry_sec=entry_t,
                        exit_sec=sim_t,
                        entry_frame=int(entry_t * 2),
                        exit_frame=int(sim_t * 2),
                    )
                )

            # Evaluate pairwise TTC near the intersection (|x|,|y| <= 55m)
            near_agents = [a for a in agents if abs(a[2][0]) <= 55.0 and abs(a[2][1]) <= 55.0]
            for i in range(len(near_agents)):
                aid, acls, apos, avel = near_agents[i]
                for j in range(i + 1, len(near_agents)):
                    bid, bcls, bpos, bvel = near_agents[j]
                    if classify_interaction_pair(acls, bcls) is None:
                        continue
                    pair_key = (min(aid, bid), max(aid, bid))
                    dist = float(np.hypot(bpos[0] - apos[0], bpos[1] - apos[1]))
                    if dist <= 30.0:
                        relevant_pairs_seen.add(pair_key)

                    ttc, _, _ = compute_ttc(
                        pos_a=apos,
                        vel_a=avel,
                        pos_b=bpos,
                        vel_b=bvel,
                        class_a=acls,
                        class_b=bcls,
                        prediction_horizon_sec=4.0,
                        collision_distance_m=2.2,
                    )
                    if ttc is not None:
                        ttc_values.append(ttc)
                        if ttc <= 1.5:
                            prev = severe_pairs.get(pair_key, 999.0)
                            severe_pairs[pair_key] = min(prev, ttc)
                        elif ttc <= 3.0:
                            prev = moderate_pairs.get(pair_key, 999.0)
                            moderate_pairs[pair_key] = min(prev, ttc)

            # Sample trajectory snapshots every 2.0s for the first 120s for 3D/2D Digital Twin playback
            if step % 4 == 0 and sim_t <= 120.0 and len(trajectory_sample) < 60:
                trajectory_sample.append(
                    {
                        "time_sec": sim_t,
                        "agents": [
                            {
                                "id": aid,
                                "class_name": acls,
                                "x": round(apos[0], 2),
                                "y": round(apos[1], 2),
                                "vx": round(avel[0], 2),
                                "vy": round(avel[1], 2),
                            }
                            for aid, acls, apos, avel in near_agents[:40]
                        ],
                    }
                )
    finally:
        traci.close()

    # Compute PETs from central conflict-zone occupancies
    for i in range(len(zone_occupancies)):
        for j in range(i + 1, len(zone_occupancies)):
            oa = zone_occupancies[i]
            ob = zone_occupancies[j]
            if oa.track_id == ob.track_id:
                continue
            if classify_interaction_pair(oa.class_name, ob.class_name) is None:
                continue
            pet_res = compute_zone_pet(oa, ob, max_pet_window_sec=4.0)
            if pet_res is not None and pet_res.pet_sec is not None:
                pet_values.append(pet_res.pet_sec)

    # Parse SUMO tripinfo.xml for real travel time & timeLoss (delay)
    durations: list[float] = []
    delays: list[float] = []
    tripinfo_file = work_dir / "tripinfo.xml"
    if tripinfo_file.exists():
        try:
            tree = ET.parse(tripinfo_file)
            root = tree.getroot()
            for elem in root.findall("tripinfo"):
                d = elem.attrib.get("duration")
                tl = elem.attrib.get("timeLoss")
                if d is not None:
                    durations.append(float(d))
                if tl is not None:
                    delays.append(float(tl))
        except Exception:
            pass

    severe_count = len(severe_pairs)
    moderate_only = len([k for k in moderate_pairs if k not in severe_pairs])
    rel_count = len(relevant_pairs_seen)
    rate = round((1000.0 * severe_count) / rel_count, 2) if rel_count > 0 else None

    return SumoRunOutput(
        sumocfg_path=str(cfg_path),
        total_vehicles=len(vehicles_seen),
        total_pedestrians=len(peds_seen),
        relevant_interactions=rel_count,
        severe_conflicts=severe_count,
        moderate_conflicts=moderate_only,
        conflict_rate_per_1000=rate,
        mean_ttc_sec=round(float(np.mean(ttc_values)), 3) if ttc_values else None,
        mean_pet_sec=round(float(np.mean(pet_values)), 3) if pet_values else None,
        avg_travel_time_sec=round(float(np.mean(durations)), 2) if durations else None,
        avg_delay_sec=round(float(np.mean(delays)), 2) if delays else None,
        trajectory_sample=trajectory_sample,
    )


def compute_simulated_reduction_pct(baseline_rate: Optional[float], intervention_rate: Optional[float]) -> Optional[float]:
    """
    Calculate simulated conflict-rate reduction only when baseline rate > 0.
    Negative values represent an increase.
    """
    if baseline_rate is None or intervention_rate is None or baseline_rate <= 0.0:
        return None
    return round(((baseline_rate - intervention_rate) / baseline_rate) * 100.0, 2)
