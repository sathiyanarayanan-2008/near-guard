import React, { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../services/api';
import type { AnalysisJob, NearMissEvent } from '../types/api';

interface RiskIntelligencePageProps {
  analyses: AnalysisJob[];
  events: NearMissEvent[];
}

export const RiskIntelligencePage: React.FC<RiskIntelligencePageProps> = ({ analyses, events }) => {
  const completed = analyses.filter((a) => a.status === 'completed');
  const [selectedId, setSelectedId] = useState(completed[0]?.id ?? '');
  const [sensitivity, setSensitivity] = useState<{
    variants: Array<{ variant: string; ttc_high_sec: number; pet_high_sec: number; counts: Record<string, number> }>;
    disclaimer: string;
  } | null>(null);

  useEffect(() => {
    if (!selectedId && completed[0]) setSelectedId(completed[0].id);
  }, [completed.length]);

  useEffect(() => {
    if (!selectedId) return;
    api.getSensitivity(selectedId).then(setSensitivity).catch(() => setSensitivity(null));
  }, [selectedId]);

  const confirmedByLevel: Record<string, number> = { High: 0, Moderate: 0, Low: 0, 'Insufficient evidence': 0 };
  const unreviewedByLevel: Record<string, number> = { High: 0, Moderate: 0, Low: 0, 'Insufficient evidence': 0 };

  for (const ev of events) {
    const lvl = ev.corrected_risk_level || ev.risk_level;
    if (ev.review_status === 'confirmed') {
      confirmedByLevel[lvl] = (confirmedByLevel[lvl] ?? 0) + 1;
    } else if (ev.review_status !== 'rejected') {
      unreviewedByLevel[lvl] = (unreviewedByLevel[lvl] ?? 0) + 1;
    }
  }

  const comparisonData = Object.keys(confirmedByLevel).map((lvl) => ({
    level: lvl,
    Confirmed: confirmedByLevel[lvl],
    Unreviewed: unreviewedByLevel[lvl],
  }));

  const sensChart = (sensitivity?.variants ?? []).map((v) => ({
    variant: v.variant,
    High: v.counts.High ?? 0,
    Moderate: v.counts.Moderate ?? 0,
    Low: v.counts.Low ?? 0,
    Insufficient: v.counts['Insufficient evidence'] ?? 0,
  }));

  return (
    <div className="space-y-6">
      <div className="glass-panel rounded-2xl p-5 space-y-2">
        <h2 className="text-base font-semibold text-white">Transparent Heuristic Risk Methodology</h2>
        <p className="text-xs text-slate-300 leading-relaxed">
          NearGuard AI classifies candidate conflicts using configurable research assumptions: calibrated TTC,
          observed conflict-zone PET (with overlapping occupancy flagged separately), minimum ground separation,
          vulnerable road-user involvement (pedestrian / two-wheeler), and ByteTrack quality scores. No single
          threshold is universally valid across all road environments.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="analysis-surface rounded-2xl p-5 space-y-3">
          <h3 className="text-base font-bold text-slate-900">Confirmed vs Unreviewed Events</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={comparisonData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="level" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="Confirmed" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Unreviewed" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="analysis-surface rounded-2xl p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-base font-bold text-slate-900">Threshold Sensitivity Analysis (±20%)</h3>
            <select
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
              className="px-2.5 py-1 rounded-lg bg-slate-100 border border-slate-300 text-xs text-slate-800"
            >
              {completed.map((a) => (
                <option key={a.id} value={a.id}>
                  Analysis {a.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </div>

          {sensChart.length > 0 ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={sensChart}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="variant" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="High" fill="#ef4444" />
                  <Bar dataKey="Moderate" fill="#f59e0b" />
                  <Bar dataKey="Low" fill="#10b981" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="text-xs text-slate-500">Complete an analysis to inspect threshold sensitivity.</p>
          )}
        </div>
      </div>
    </div>
  );
};
