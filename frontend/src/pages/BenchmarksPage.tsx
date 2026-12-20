import React, { useEffect, useState } from 'react';
import { BarChart3, Play } from 'lucide-react';
import { api } from '../services/api';
import type { BenchmarkRun } from '../types/api';

export const BenchmarksPage: React.FC = () => {
  const [runs, setRuns] = useState<BenchmarkRun[]>([]);
  const [runningType, setRunningType] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setRuns(await api.listBenchmarks());
  }

  useEffect(() => {
    load().catch(() => {});
  }, []);

  async function trigger(benchmarkType: string) {
    setError(null);
    setRunningType(benchmarkType);
    try {
      await api.runBenchmark({ benchmark_type: benchmarkType, confidence_threshold: 0.35 });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Benchmark failed.');
    } finally {
      setRunningType(null);
    }
  }

  const buttons = [
    { id: 'near_miss_fixtures', label: 'Run Benchmark 2: Near-Miss F1 Fixtures' },
    { id: 'object_detection', label: 'Run Benchmark 1: YOLOv8n Detection Check' },
    { id: 'processing_performance', label: 'Run Benchmark 3: Measured Pipeline FPS' },
    { id: 'simulation_comparison', label: 'Run Benchmark 4: SUMO Intervention Summary' },
  ];

  return (
    <div className="space-y-6">
      <div className="glass-panel rounded-2xl p-5 space-y-3">
        <h2 className="text-base font-semibold text-white flex items-center gap-2">
          <BarChart3 className="w-4 h-4 text-cyan-400" /> Safety Benchmarking &amp; Reproducible Validation
        </h2>
        <p className="text-xs text-slate-300">
          Proposed evaluation targets: Event F1 ≥ 0.80 on held-out/fixture data and ≥ 20% simulated severe-conflict
          rate reduction in SUMO. All numbers shown below are actual computed outputs from this environment—never invented.
        </p>

        <div className="flex flex-wrap gap-2.5 pt-1">
          {buttons.map((b) => (
            <button
              key={b.id}
              type="button"
              disabled={runningType !== null}
              onClick={() => trigger(b.id)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-cyan-500/15 hover:bg-cyan-500/25 text-cyan-200 border border-cyan-500/30 text-xs font-medium disabled:opacity-50"
            >
              <Play className="w-3.5 h-3.5" />
              {runningType === b.id ? 'Executing...' : b.label}
            </button>
          ))}
        </div>

        {error && (
          <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300">{error}</div>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {runs.map((r) => (
          <div key={r.id} className="analysis-surface rounded-2xl p-5 space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">{r.name}</h3>
              <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">{r.benchmark_type}</span>
            </div>
            <div className="text-slate-500">Dataset: {r.dataset_label}</div>
            <pre className="p-3 rounded-xl bg-slate-900 text-cyan-200 overflow-x-auto text-[11px]">
              {JSON.stringify(r.metrics, null, 2)}
            </pre>
            {r.notes && <p className="text-slate-600">{r.notes}</p>}
          </div>
        ))}
        {runs.length === 0 && (
          <div className="glass-panel rounded-2xl p-6 text-xs text-slate-400 md:col-span-2">
            No benchmark runs executed yet. Click any benchmark button above to measure real metrics.
          </div>
        )}
      </div>
    </div>
  );
};
