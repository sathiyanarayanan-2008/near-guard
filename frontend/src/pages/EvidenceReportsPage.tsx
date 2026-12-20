import React, { useState } from 'react';
import { Download, FileText, Search, Trash2 } from 'lucide-react';
import { api, apiUrl, getAuthToken } from '../services/api';
import type { AnalysisJob, NearMissEvent } from '../types/api';

interface EvidenceReportsPageProps {
  analyses: AnalysisJob[];
  events: NearMissEvent[];
  onRefresh: () => Promise<void>;
}

export const EvidenceReportsPage: React.FC<EvidenceReportsPageProps> = ({
  analyses,
  events,
  onRefresh,
}) => {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const filteredEvents = events.filter((ev) => {
    if (statusFilter && ev.review_status !== statusFilter) return false;
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return (
      ev.class_a.toLowerCase().includes(q) ||
      ev.class_b.toLowerCase().includes(q) ||
      ev.zone_name.toLowerCase().includes(q) ||
      ev.explanation.toLowerCase().includes(q)
    );
  });

  async function handleDeleteAnalysis(id: string) {
    setError(null);
    setDeletingId(id);
    try {
      await api.deleteAnalysis(id);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete analysis job.');
    } finally {
      setDeletingId(null);
    }
  }

  function handleReportClick(e: React.MouseEvent<HTMLAnchorElement>, analysisId: string, format: 'pdf' | 'csv' | 'json') {
    if (getAuthToken()) {
      e.preventDefault();
      setError(null);
      api.downloadReport(analysisId, format).catch((err) => {
        setError(err instanceof Error ? err.message : 'Report download failed.');
      });
    }
  }

  return (
    <div className="space-y-6">
      {error && (
        <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300">{error}</div>
      )}
      {/* Export Reports & Data Retention */}
      <div className="analysis-surface rounded-2xl p-5 space-y-4">
        <div>
          <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <FileText className="w-4 h-4 text-cyan-700" /> Black Box Evidence Reports &amp; Retention Controls
          </h2>
          <p className="text-xs text-slate-500">
            Best-effort frontal-face blurring is applied to saved evidence frames where detected. Complete anonymization
            of all faces and license plates is NOT claimed.
          </p>
        </div>

        {analyses.length === 0 ? (
          <p className="text-xs text-slate-500">No analysis jobs recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-3">Analysis ID</th>
                  <th className="py-2 pr-3">Model</th>
                  <th className="py-2 pr-3">Calibration</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Exports</th>
                  <th className="py-2 pr-3">Delete</th>
                </tr>
              </thead>
              <tbody>
                {analyses.map((a) => (
                  <tr key={a.id} className="border-b border-slate-100">
                    <td className="py-2 pr-3 font-mono text-slate-800">{a.id.slice(0, 10)}</td>
                    <td className="py-2 pr-3">{a.model_name} (conf ≥ {a.confidence_threshold})</td>
                    <td className="py-2 pr-3">{a.is_calibrated ? 'Calibrated' : 'Uncalibrated'}</td>
                    <td className="py-2 pr-3 uppercase font-medium">{a.status}</td>
                    <td className="py-2 pr-3 space-x-2">
                      <a href={apiUrl(`/api/reports/${a.id}?format=pdf`)} onClick={(e) => handleReportClick(e, a.id, 'pdf')} className="inline-flex items-center gap-1 text-cyan-700 hover:underline font-medium">
                        <Download className="w-3 h-3" /> PDF
                      </a>
                      <a href={apiUrl(`/api/reports/${a.id}?format=csv`)} onClick={(e) => handleReportClick(e, a.id, 'csv')} className="inline-flex items-center gap-1 text-teal-700 hover:underline font-medium">
                        CSV
                      </a>
                      <a href={apiUrl(`/api/reports/${a.id}?format=json`)} onClick={(e) => handleReportClick(e, a.id, 'json')} className="inline-flex items-center gap-1 text-slate-700 hover:underline font-medium">
                        JSON
                      </a>
                    </td>
                    <td className="py-2 pr-3">
                      <button
                        type="button"
                        disabled={deletingId === a.id}
                        onClick={() => handleDeleteAnalysis(a.id)}
                        className="inline-flex items-center gap-1 text-red-600 hover:text-red-700"
                      >
                        <Trash2 className="w-3.5 h-3.5" /> Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Evidence Search & Gallery */}
      <div className="glass-panel rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-base font-semibold text-white">Event Evidence Vault</h3>
          <div className="flex flex-wrap gap-2 text-xs">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
              <input
                type="text"
                placeholder="Search road user, zone..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="pl-8 pr-3 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-white"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-white"
            >
              <option value="">All Review States</option>
              <option value="unreviewed">Unreviewed</option>
              <option value="confirmed">Confirmed</option>
              <option value="rejected">Rejected</option>
              <option value="uncertain">Uncertain</option>
            </select>
          </div>
        </div>

        {filteredEvents.length === 0 ? (
          <p className="text-xs text-slate-400">No matching evidence records found.</p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {filteredEvents.map((ev) => (
              <div key={ev.id} className="p-4 rounded-xl bg-slate-900/70 border border-slate-800 space-y-2 text-xs">
                {ev.evidence_frame_path && (
                  <img
                    src={apiUrl(`/api/events/${ev.id}/evidence-frame`)}
                    alt="Annotated event frame"
                    className="w-full h-44 object-contain rounded-lg bg-black border border-slate-800"
                  />
                )}
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-white capitalize">
                    {ev.class_a} (#{ev.track_a_id}) ↔ {ev.class_b} (#{ev.track_b_id})
                  </span>
                  <span className="text-cyan-300 uppercase">{ev.review_status}</span>
                </div>
                <div className="text-slate-400">
                  Model: {ev.model_name} ({ev.model_version}) • Calib: {ev.calibration_version}
                </div>
                <p className="text-slate-300">{ev.explanation}</p>
                {ev.reviewer_notes && (
                  <div className="text-emerald-300 bg-emerald-500/10 p-2 rounded">
                    Reviewer Note ({ev.reviewed_by || 'reviewer'}): {ev.reviewer_notes}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
