import React from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Cpu,
  Download,
  Eye,
  ShieldCheck,
  Video,
} from 'lucide-react';
import { Intersection3DScene } from '../components/Intersection3DScene';
import { api, apiUrl, getAuthToken } from '../services/api';
import type { AnalysisJob, DashboardSummary } from '../types/api';

interface OverviewPageProps {
  summary: DashboardSummary | null;
  latestAnalysis: AnalysisJob | null;
  onNavigate: (page: string) => void;
  error: string | null;
}

export const OverviewPage: React.FC<OverviewPageProps> = ({
  summary,
  latestAnalysis,
  onNavigate,
  error,
}) => {
  const kpis = [
    {
      label: 'Analyses Completed',
      value: summary ? String(summary.total_analyses_completed) : '—',
      sub: `${summary?.total_videos_uploaded ?? 0} uploaded clips`,
      icon: Video,
      accent: 'text-cyan-400',
    },
    {
      label: 'Processed Video Duration',
      value: summary ? `${summary.processed_video_duration_sec.toFixed(1)}s` : '—',
      sub: `${summary?.total_detections ?? 0} real detections`,
      icon: Clock,
      accent: 'text-teal-400',
    },
    {
      label: 'Near-Miss Candidates',
      value: summary ? String(summary.near_miss_candidates) : '—',
      sub: `${summary?.confirmed_conflicts ?? 0} confirmed • ${summary?.unreviewed_events ?? 0} unreviewed`,
      icon: AlertTriangle,
      accent: 'text-amber-400',
    },
    {
      label: 'Confirmed Severe Rate',
      value:
        summary?.confirmed_severe_rate_per_1000 !== null && summary?.confirmed_severe_rate_per_1000 !== undefined
          ? `${summary.confirmed_severe_rate_per_1000}`
          : 'Insufficient data',
      sub: 'per 1,000 relevant interactions',
      icon: ShieldCheck,
      accent: 'text-emerald-400',
    },
  ];

  return (
    <div className="space-y-6">
      {/* Hero Banner + 3D Scene */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-stretch">
        <div className="xl:col-span-5 glass-panel rounded-2xl p-6 flex flex-col justify-between space-y-5">
          <div className="space-y-3">
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-teal-500/15 text-teal-300 border border-teal-500/30">
              Theme: Protecting Two-Wheeler Riders &amp; Pedestrians
            </span>
            <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-white">
              Proactive Near-Miss Detection &amp; Safety Digital Twin
            </h2>
            <p className="text-sm text-slate-300 leading-relaxed">
              NearGuard AI combines lightweight YOLOv8 computer vision, ByteTrack persistent multi-object tracking,
              homography ground-plane estimation, and TTC/PET conflict scoring with an Eclipse SUMO Digital Twin
              to compare road safety interventions before a supervised field pilot.
            </p>
          </div>

          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() => onNavigate('road-vision')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-sm transition"
            >
              <Eye className="w-4 h-4" /> Analyze Road Footage
            </button>
            <button
              type="button"
              onClick={() => onNavigate('digital-twin')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 border border-slate-700 font-medium text-sm transition"
            >
              <Cpu className="w-4 h-4 text-teal-400" /> Open SUMO Digital Twin
            </button>
          </div>
        </div>

        <div className="xl:col-span-7">
          <Intersection3DScene />
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-sm text-red-300">
          Could not load live dashboard summary: {error}
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <div key={kpi.label} className="glass-panel rounded-2xl p-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wider text-slate-400">{kpi.label}</span>
                <Icon className={`w-4 h-4 ${kpi.accent}`} />
              </div>
              <div className="mt-2 text-2xl font-bold text-white">{kpi.value}</div>
              <div className="mt-1 text-xs text-slate-400">{kpi.sub}</div>
            </div>
          );
        })}
      </div>

      {/* Recommendations + Latest Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 analysis-surface rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-base font-bold text-slate-900">Evidence-Linked Engineering Recommendations</h3>
              <p className="text-xs text-slate-500">
                Generated by transparent rules from verified database evidence. Final decisions belong to qualified road safety engineers.
              </p>
            </div>
            {latestAnalysis && (
              <a
                href={apiUrl(`/api/reports/${latestAnalysis.id}?format=pdf`)}
                onClick={(e) => {
                  if (getAuthToken()) {
                    e.preventDefault();
                    api.downloadReport(latestAnalysis.id, 'pdf').catch(() => {});
                  }
                }}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-medium hover:bg-slate-800"
              >
                <Download className="w-3.5 h-3.5" /> Latest PDF Assessment
              </a>
            )}
          </div>

          <div className="space-y-3">
            {(summary?.recommendations ?? []).map((rec) => (
              <div key={rec.id} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-sm text-slate-900">{rec.title}</span>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-semibold uppercase ${
                      rec.severity === 'high'
                        ? 'bg-red-100 text-red-700'
                        : rec.severity === 'moderate'
                        ? 'bg-amber-100 text-amber-800'
                        : 'bg-slate-200 text-slate-700'
                    }`}
                  >
                    {rec.severity}
                  </span>
                </div>
                <p className="text-xs text-slate-700">{rec.rationale}</p>
                <p className="text-[11px] text-slate-500 font-medium">Evidence: {rec.evidence_summary}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="lg:col-span-5 glass-panel rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-semibold text-white">Latest SUMO Comparisons</h3>
            <button
              type="button"
              onClick={() => onNavigate('digital-twin')}
              className="text-xs text-cyan-400 hover:underline inline-flex items-center gap-1"
            >
              Simulate <ArrowRight className="w-3 h-3" />
            </button>
          </div>

          {summary && summary.latest_simulations.length > 0 ? (
            <div className="space-y-2.5">
              {summary.latest_simulations.slice(0, 4).map((sim) => (
                <div key={sim.id} className="p-3 rounded-xl bg-slate-900/70 border border-slate-800 text-xs flex items-center justify-between gap-2">
                  <div>
                    <div className="font-medium text-slate-100">{sim.scenario_name}</div>
                    <div className="text-slate-400">
                      Seed {sim.random_seed} • {sim.severe_conflicts} severe conflicts (rate:{' '}
                      {sim.conflict_rate_per_1000 ?? 'N/A'}/1k)
                    </div>
                  </div>
                  {sim.reduction_vs_baseline_pct !== null && (
                    <span
                      className={`px-2 py-1 rounded-lg font-semibold ${
                        sim.reduction_vs_baseline_pct >= 0
                          ? 'bg-emerald-500/15 text-emerald-300'
                          : 'bg-red-500/15 text-red-300'
                      }`}
                    >
                      {sim.reduction_vs_baseline_pct >= 0 ? `-${sim.reduction_vs_baseline_pct}%` : `+${Math.abs(sim.reduction_vs_baseline_pct)}%`}
                    </span>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 text-xs text-slate-400">
              No SUMO simulation runs executed yet. Visit Safety Digital Twin to run matched baseline vs intervention comparisons.
            </div>
          )}

          <div className="pt-2 border-t border-slate-800 text-xs text-slate-400 flex items-start gap-2">
            <CheckCircle2 className="w-4 h-4 text-teal-400 shrink-0 mt-0.5" />
            <span>{summary?.disclaimer ?? 'Advisory road safety research prototype only.'}</span>
          </div>
        </div>
      </div>
    </div>
  );
};
