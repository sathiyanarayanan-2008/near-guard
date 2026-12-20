import React, { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { AlertTriangle, Cpu, Play } from 'lucide-react';
import { api } from '../services/api';
import type { SimulationRun, SystemDependenciesResponse } from '../types/api';

interface DigitalTwinPageProps {
  deps: SystemDependenciesResponse | null;
}

export const DigitalTwinPage: React.FC<DigitalTwinPageProps> = ({ deps }) => {
  const [runs, setRuns] = useState<SimulationRun[]>([]);
  const [selectedRun, setSelectedRun] = useState<SimulationRun | null>(null);
  const [frameIdx, setFrameIdx] = useState(0);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [baselineSpeed, setBaselineSpeed] = useState(50);
  const [interventionSpeed, setInterventionSpeed] = useState(30);
  const [vehicleDemand, setVehicleDemand] = useState(420);
  const [motoShare, setMotoShare] = useState(0.35);
  const [pedDemand, setPedDemand] = useState(180);
  const [durationSec, setDurationSec] = useState(240);
  const [includeCrossing, setIncludeCrossing] = useState(true);

  async function loadRuns() {
    const list = await api.listSimulations();
    setRuns(list);
    if (list.length > 0 && !selectedRun) {
      setSelectedRun(list[0]);
      setFrameIdx(0);
    }
  }

  useEffect(() => {
    loadRuns().catch(() => {});
  }, []);

  async function handleRunComparison(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setRunning(true);
    try {
      const res = await api.runSimulationPair({
        approach_speed_baseline_kmh: baselineSpeed,
        approach_speed_intervention_kmh: interventionSpeed,
        vehicle_demand_vph: vehicleDemand,
        motorcycle_share: motoShare,
        pedestrian_demand_pph: pedDemand,
        seeds: [42, 101],
        duration_sec: durationSec,
        include_crossing_protection: includeCrossing,
      });
      await loadRuns();
      if (res.runs.length > 0) {
        setSelectedRun(res.runs[0]);
        setFrameIdx(0);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'SUMO execution failed.');
    } finally {
      setRunning(false);
    }
  }

  const sumoReady = deps ? deps.sumo.available && deps.traci.available : true;

  const chartData = runs.slice(0, 6).reverse().map((r) => ({
    name: `${r.scenario_type ?? 'run'} (s${r.random_seed})`,
    rate: r.conflict_rate_per_1000 ?? 0,
    severe: r.severe_conflicts,
    delay: r.avg_delay_sec ?? 0,
  }));

  const currentSnapshot = selectedRun?.trajectory_sample?.[frameIdx] ?? null;

  return (
    <div className="space-y-6">
      <div className="glass-panel rounded-2xl p-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Cpu className="w-4 h-4 text-cyan-400" /> Eclipse SUMO + TraCI Safety Digital Twin
          </h2>
          <p className="text-xs text-slate-300 mt-1">
            Illustrative simulated 4-leg urban intersection (not calibrated to a physical site). Compares Scenario A
            (Baseline), Scenario B (Speed Management), and Scenario C (Signalized Crossing Protection) using matched
            demand and random seeds.
          </p>
        </div>
        <span className="px-3 py-1 rounded-full text-xs bg-amber-500/15 text-amber-300 border border-amber-500/30">
          Simulated Proxy Metrics — Not Field Crash Reduction
        </span>
      </div>

      {!sumoReady && deps && (
        <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-200 space-y-1">
          <div className="font-semibold flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4" /> Eclipse SUMO / TraCI Unavailable on Host
          </div>
          <p>{deps.sumo.details}</p>
          <p className="text-slate-300">Setup: {deps.sumo.setup_hint || 'Install eclipse-sumo and traci via pip or set SUMO_HOME.'}</p>
        </div>
      )}

      {error && (
        <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300">{error}</div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Configuration Form */}
        <form onSubmit={handleRunComparison} className="lg:col-span-5 glass-panel rounded-2xl p-5 space-y-3 text-xs">
          <h3 className="text-sm font-semibold text-white">Matched Intervention Comparison</h3>

          <div className="grid grid-cols-2 gap-3">
            <label className="space-y-1">
              <span className="text-slate-300">Baseline Speed (km/h)</span>
              <input
                type="number"
                value={baselineSpeed}
                onChange={(e) => setBaselineSpeed(parseFloat(e.target.value) || 50)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-300">Intervention Speed (km/h)</span>
              <input
                type="number"
                value={interventionSpeed}
                onChange={(e) => setInterventionSpeed(parseFloat(e.target.value) || 30)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-300">Vehicle Demand (veh/hr)</span>
              <input
                type="number"
                value={vehicleDemand}
                onChange={(e) => setVehicleDemand(parseInt(e.target.value, 10) || 420)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-300">Pedestrian Demand (ped/hr)</span>
              <input
                type="number"
                value={pedDemand}
                onChange={(e) => setPedDemand(parseInt(e.target.value, 10) || 180)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-300">Motorcycle Share (0–0.85)</span>
              <input
                type="number"
                step="0.05"
                min={0}
                max={0.85}
                value={motoShare}
                onChange={(e) => setMotoShare(parseFloat(e.target.value) || 0.35)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-300">Sim Horizon (sec)</span>
              <input
                type="number"
                min={60}
                max={900}
                value={durationSec}
                onChange={(e) => setDurationSec(parseInt(e.target.value, 10) || 240)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
              />
            </label>
          </div>

          <label className="flex items-center gap-2 text-slate-300 pt-1">
            <input
              type="checkbox"
              checked={includeCrossing}
              onChange={(e) => setIncludeCrossing(e.target.checked)}
            />
            Include Scenario C (Signalized Crossing Protection)
          </label>

          <button
            type="submit"
            disabled={running || !sumoReady}
            className="w-full py-2.5 rounded-xl bg-cyan-500 hover:bg-cyan-400 disabled:opacity-50 text-slate-950 font-semibold text-sm inline-flex items-center justify-center gap-2"
          >
            <Play className="w-4 h-4" />
            {running ? 'Running Real SUMO Scenarios (2 seeds)...' : 'Run SUMO Comparison (Matched Seeds 42 & 101)'}
          </button>
        </form>

        {/* TraCI Trajectory Playback */}
        <div className="lg:col-span-7 glass-panel rounded-2xl p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white">SUMO TraCI Trajectory Playback</h3>
            <select
              value={selectedRun?.id ?? ''}
              onChange={(e) => {
                const found = runs.find((r) => r.id === e.target.value) ?? null;
                setSelectedRun(found);
                setFrameIdx(0);
              }}
              className="px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white"
            >
              {runs.length === 0 && <option value="">No SUMO runs yet</option>}
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.scenario_name ?? r.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </div>

          {selectedRun && selectedRun.trajectory_sample.length > 0 ? (
            <div className="space-y-2">
              <svg viewBox="-60 -60 120 120" className="w-full h-64 bg-[#071124] rounded-xl border border-slate-800">
                <rect x="-60" y="-7" width="120" height="14" fill="#18253f" />
                <rect x="-7" y="-60" width="14" height="120" fill="#18253f" />
                <rect x="-12" y="-12" width="24" height="24" fill="none" stroke="#ef4444" strokeDasharray="2 2" strokeWidth="0.6" />
                {(currentSnapshot?.agents ?? []).map((ag) => {
                  const color =
                    ag.class_name === 'pedestrian'
                      ? '#14b8a6'
                      : ag.class_name === 'motorcycle'
                      ? '#f59e0b'
                      : '#38bdf8';
                  const r = ag.class_name === 'pedestrian' ? 1.3 : ag.class_name === 'motorcycle' ? 1.6 : 2.1;
                  return <circle key={ag.id} cx={ag.x} cy={-ag.y} r={r} fill={color} />;
                })}
              </svg>
              <div className="flex items-center gap-3 text-xs text-slate-300">
                <span>t = {currentSnapshot?.time_sec ?? 0}s</span>
                <input
                  type="range"
                  min={0}
                  max={Math.max(0, selectedRun.trajectory_sample.length - 1)}
                  value={frameIdx}
                  onChange={(e) => setFrameIdx(parseInt(e.target.value, 10))}
                  className="flex-1 accent-cyan-400"
                />
                <span>{currentSnapshot?.agents.length ?? 0} active road users</span>
              </div>
            </div>
          ) : (
            <div className="h-64 flex items-center justify-center text-xs text-slate-400 border border-slate-800 rounded-xl">
              Execute a SUMO scenario to inspect live TraCI vehicle, motorcycle, and pedestrian trajectories.
            </div>
          )}
        </div>
      </div>

      {/* Comparison Charts & Table */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 analysis-surface rounded-2xl p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-3">Conflict Rate per 1,000 Interactions</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="rate" name="Rate / 1k" fill="#0891b2" />
                <Bar dataKey="delay" name="Avg Delay (s)" fill="#f59e0b" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="lg:col-span-7 analysis-surface rounded-2xl p-5 overflow-x-auto">
          <h3 className="text-sm font-bold text-slate-900 mb-3">Executed SUMO Scenario Comparison</h3>
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-2 pr-2">Scenario</th>
                <th className="py-2 pr-2">Seed</th>
                <th className="py-2 pr-2">Veh / Ped</th>
                <th className="py-2 pr-2">Severe</th>
                <th className="py-2 pr-2">Rate / 1k</th>
                <th className="py-2 pr-2">Avg Delay</th>
                <th className="py-2 pr-2">Reduction vs Base</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id} className="border-b border-slate-100">
                  <td className="py-2 pr-2 font-medium text-slate-900">{r.scenario_name ?? r.scenario_type}</td>
                  <td className="py-2 pr-2">{r.random_seed}</td>
                  <td className="py-2 pr-2">{r.total_vehicles} / {r.total_pedestrians}</td>
                  <td className="py-2 pr-2">{r.severe_conflicts}</td>
                  <td className="py-2 pr-2">{r.conflict_rate_per_1000 ?? 'N/A'}</td>
                  <td className="py-2 pr-2">{r.avg_delay_sec !== null ? `${r.avg_delay_sec}s` : 'N/A'}</td>
                  <td className="py-2 pr-2 font-semibold">
                    {r.reduction_vs_baseline_pct !== null
                      ? `${r.reduction_vs_baseline_pct > 0 ? '-' : '+'}${Math.abs(r.reduction_vs_baseline_pct)}%`
                      : 'Baseline'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
