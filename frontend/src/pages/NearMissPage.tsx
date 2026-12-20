import React, { useState } from 'react';
import { Check, HelpCircle, Sliders, XCircle } from 'lucide-react';
import { api, apiUrl } from '../services/api';
import type { NearMissEvent, RiskThresholdsConfig } from '../types/api';

interface NearMissPageProps {
  events: NearMissEvent[];
  thresholds: RiskThresholdsConfig;
  onChangeThresholds: (t: RiskThresholdsConfig) => void;
  onRefresh: () => Promise<void>;
}

export const NearMissPage: React.FC<NearMissPageProps> = ({
  events,
  thresholds,
  onChangeThresholds,
  onRefresh,
}) => {
  const [tab, setTab] = useState<'unreviewed' | 'confirmed' | 'all'>('unreviewed');
  const [selectedEvent, setSelectedEvent] = useState<NearMissEvent | null>(null);
  const [notes, setNotes] = useState('');
  const [correctedRisk, setCorrectedRisk] = useState<string>('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const unreviewed = events.filter((e) => e.review_status === 'unreviewed' || e.review_status === 'uncertain');
  const confirmed = events.filter((e) => e.review_status === 'confirmed');
  const visible = tab === 'unreviewed' ? unreviewed : tab === 'confirmed' ? confirmed : events;

  async function submitReview(status: 'confirmed' | 'rejected' | 'uncertain') {
    if (!selectedEvent) return;
    setError(null);
    setSaving(true);
    try {
      const updated = await api.reviewEvent(selectedEvent.id, {
        review_status: status,
        corrected_risk_level: correctedRisk || null,
        reviewer_notes: notes || undefined,
      });
      setSelectedEvent(updated);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save review decision.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      {error && (
        <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300">{error}</div>
      )}
      {/* Configurable Thresholds */}
      <div className="glass-panel rounded-2xl p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Sliders className="w-4 h-4 text-cyan-400" /> Research-Assumption Near-Miss Thresholds
          </h2>
          <span className="text-xs text-slate-400">Applied to new analysis runs</span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <label className="space-y-1">
            <span className="text-slate-300">High TTC ≤ (s)</span>
            <input
              type="number"
              step="0.1"
              value={thresholds.ttc_high_sec}
              onChange={(e) => onChangeThresholds({ ...thresholds, ttc_high_sec: parseFloat(e.target.value) || 1.5 })}
              className="w-full px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-white"
            />
          </label>
          <label className="space-y-1">
            <span className="text-slate-300">Moderate TTC ≤ (s)</span>
            <input
              type="number"
              step="0.1"
              value={thresholds.ttc_moderate_sec}
              onChange={(e) => onChangeThresholds({ ...thresholds, ttc_moderate_sec: parseFloat(e.target.value) || 3.0 })}
              className="w-full px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-white"
            />
          </label>
          <label className="space-y-1">
            <span className="text-slate-300">High PET ≤ (s)</span>
            <input
              type="number"
              step="0.1"
              value={thresholds.pet_high_sec}
              onChange={(e) => onChangeThresholds({ ...thresholds, pet_high_sec: parseFloat(e.target.value) || 1.0 })}
              className="w-full px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-white"
            />
          </label>
          <label className="space-y-1">
            <span className="text-slate-300">Min Track Quality</span>
            <input
              type="number"
              step="0.05"
              min={0}
              max={1}
              value={thresholds.min_track_quality}
              onChange={(e) => onChangeThresholds({ ...thresholds, min_track_quality: parseFloat(e.target.value) || 0.35 })}
              className="w-full px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-white"
            />
          </label>
        </div>
      </div>

      {/* Tabs: Unreviewed vs Confirmed */}
      <div className="flex flex-wrap gap-2 text-xs">
        <button
          type="button"
          onClick={() => setTab('unreviewed')}
          className={`px-3.5 py-2 rounded-xl font-medium border ${
            tab === 'unreviewed' ? 'bg-amber-500/20 text-amber-300 border-amber-400/40' : 'bg-slate-900 text-slate-300 border-slate-800'
          }`}
        >
          Unreviewed / Uncertain ({unreviewed.length})
        </button>
        <button
          type="button"
          onClick={() => setTab('confirmed')}
          className={`px-3.5 py-2 rounded-xl font-medium border ${
            tab === 'confirmed' ? 'bg-emerald-500/20 text-emerald-300 border-emerald-400/40' : 'bg-slate-900 text-slate-300 border-slate-800'
          }`}
        >
          Confirmed Conflicts ({confirmed.length})
        </button>
        <button
          type="button"
          onClick={() => setTab('all')}
          className={`px-3.5 py-2 rounded-xl font-medium border ${
            tab === 'all' ? 'bg-cyan-500/20 text-cyan-300 border-cyan-400/40' : 'bg-slate-900 text-slate-300 border-slate-800'
          }`}
        >
          All Events ({events.length})
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Event List */}
        <div className="lg:col-span-6 space-y-3">
          {visible.length === 0 ? (
            <div className="glass-panel rounded-2xl p-6 text-sm text-slate-400">
              No events in this queue. If an analyzed clip contained zero conflicts under current thresholds, NearGuard AI honestly reports zero events rather than manufacturing candidates.
            </div>
          ) : (
            visible.map((ev) => {
              const effRisk = ev.corrected_risk_level || ev.risk_level;
              return (
                <button
                  key={ev.id}
                  type="button"
                  onClick={() => {
                    setSelectedEvent(ev);
                    setNotes(ev.reviewer_notes ?? '');
                    setCorrectedRisk(ev.corrected_risk_level ?? '');
                  }}
                  className={`w-full text-left glass-panel rounded-2xl p-4 space-y-2 transition border ${
                    selectedEvent?.id === ev.id ? 'border-cyan-400' : 'border-slate-800 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-white capitalize">
                      {ev.class_a} (#{ev.track_a_id}) ↔ {ev.class_b} (#{ev.track_b_id})
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                        effRisk === 'High'
                          ? 'bg-red-500/20 text-red-300'
                          : effRisk === 'Moderate'
                          ? 'bg-amber-500/20 text-amber-300'
                          : effRisk === 'Low'
                          ? 'bg-emerald-500/20 text-emerald-300'
                          : 'bg-slate-700 text-slate-300'
                      }`}
                    >
                      {effRisk}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-3 text-xs text-slate-300">
                    <span>t = {ev.timestamp_sec.toFixed(2)}s</span>
                    <span>TTC: {ev.ttc_min_sec !== null ? `${ev.ttc_min_sec.toFixed(2)}s` : 'N/A'}</span>
                    <span>
                      PET: {ev.overlapping_occupancy ? 'Overlapping' : ev.pet_sec !== null ? `${ev.pet_sec.toFixed(2)}s` : 'N/A'}
                    </span>
                    <span className="text-cyan-300 uppercase">{ev.review_status}</span>
                  </div>
                  <p className="text-xs text-slate-400 line-clamp-2">{ev.explanation}</p>
                </button>
              );
            })
          )}
        </div>

        {/* Review Inspector */}
        <div className="lg:col-span-6 analysis-surface rounded-2xl p-5 space-y-4">
          {selectedEvent ? (
            <>
              <div className="flex items-center justify-between">
                <h3 className="text-base font-bold text-slate-900">Human Review &amp; Conflict Evidence</h3>
                <span className="text-xs font-medium px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">
                  {selectedEvent.is_calibrated ? 'Calibrated Metric' : 'Uncalibrated Image-Space'}
                </span>
              </div>

              {selectedEvent.evidence_frame_path && (
                <img
                  src={apiUrl(`/api/events/${selectedEvent.id}/evidence-frame`)}
                  alt="Near-miss evidence frame"
                  className="w-full rounded-xl border border-slate-200 max-h-64 object-contain bg-slate-950"
                />
              )}

              <p className="text-xs text-slate-700 bg-slate-50 p-3 rounded-xl border border-slate-200">
                {selectedEvent.explanation}
              </p>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="block text-slate-600 mb-1">Correct Risk Classification</label>
                  <select
                    value={correctedRisk}
                    onChange={(e) => setCorrectedRisk(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-white border border-slate-300 text-slate-900"
                  >
                    <option value="">Keep ({selectedEvent.risk_level})</option>
                    <option value="High">High</option>
                    <option value="Moderate">Moderate</option>
                    <option value="Low">Low</option>
                    <option value="Insufficient evidence">Insufficient evidence</option>
                  </select>
                </div>
                <div>
                  <label className="block text-slate-600 mb-1">Zone &amp; Speed</label>
                  <div className="px-3 py-2 rounded-lg bg-slate-100 text-slate-700">
                    {selectedEvent.zone_name} • {selectedEvent.max_speed_kmh ? `${selectedEvent.max_speed_kmh} km/h` : 'Speed N/A'}
                  </div>
                </div>
              </div>

              <div>
                <label className="block text-xs text-slate-600 mb-1">Reviewer Notes</label>
                <textarea
                  rows={2}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Document road-user behavior, occlusion, or false-positive reasoning..."
                  className="w-full px-3 py-2 rounded-lg bg-white border border-slate-300 text-xs text-slate-900"
                />
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => submitReview('confirmed')}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold"
                >
                  <Check className="w-3.5 h-3.5" /> Confirm Conflict
                </button>
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => submitReview('rejected')}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-red-600 hover:bg-red-500 text-white text-xs font-semibold"
                >
                  <XCircle className="w-3.5 h-3.5" /> Reject False Positive
                </button>
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => submitReview('uncertain')}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold"
                >
                  <HelpCircle className="w-3.5 h-3.5" /> Mark Uncertain
                </button>
              </div>
            </>
          ) : (
            <p className="text-sm text-slate-500">Select a candidate near-miss event on the left to inspect evidence and review.</p>
          )}
        </div>
      </div>
    </div>
  );
};
