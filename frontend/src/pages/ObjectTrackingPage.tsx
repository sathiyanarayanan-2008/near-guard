import React, { useEffect, useState } from 'react';
import { CheckCircle2, Crosshair, Map, RotateCcw, ShieldAlert } from 'lucide-react';
import { api, apiUrl } from '../services/api';
import type { AnalysisJob, Calibration, ConflictZone, ObjectTrack, VideoUpload } from '../types/api';

interface ObjectTrackingPageProps {
  videos: VideoUpload[];
  analyses: AnalysisJob[];
  selectedVideoId: string | null;
  onSelectVideo: (id: string) => void;
}

export const ObjectTrackingPage: React.FC<ObjectTrackingPageProps> = ({
  videos,
  analyses,
  selectedVideoId,
  onSelectVideo,
}) => {
  const selectedVideo = videos.find((v) => v.id === selectedVideoId) ?? videos[0] ?? null;
  const completedForVideo = analyses.filter(
    (a) => (!selectedVideo || a.video_id === selectedVideo.id) && a.status === 'completed'
  );
  const [selectedAnalysisId, setSelectedAnalysisId] = useState<string>('');
  const [tracks, setTracks] = useState<ObjectTrack[]>([]);
  const [calibrations, setCalibrations] = useState<Calibration[]>([]);
  const [zones, setZones] = useState<ConflictZone[]>([]);

  // Interactive calibration state
  const [mode, setMode] = useState<'calibrate' | 'zone'>('calibrate');
  const [imgPoints, setImgPoints] = useState<number[][]>([]);
  const [groundPoints, setGroundPoints] = useState<number[][]>([
    [0, 0],
    [10, 0],
    [10, 8],
    [0, 8],
  ]);
  const [zonePoints, setZonePoints] = useState<number[][]>([]);
  const [zoneName, setZoneName] = useState('Primary Pedestrian Crossing');
  const [calibMsg, setCalibMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setSelectedAnalysisId(completedForVideo[0]?.id ?? '');
    if (selectedVideo) {
      api.listCalibrations(selectedVideo.id).then(setCalibrations).catch(() => {});
      api.listZones(selectedVideo.id).then(setZones).catch(() => {});
    }
  }, [selectedVideo?.id, completedForVideo.length]);

  useEffect(() => {
    if (!selectedAnalysisId) {
      setTracks([]);
      return;
    }
    api.getTracks(selectedAnalysisId, false).then(setTracks).catch(() => {});
  }, [selectedAnalysisId]);

  function handleImageClick(e: React.MouseEvent<HTMLImageElement>) {
    if (!selectedVideo) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const scaleX = selectedVideo.width / rect.width;
    const scaleY = selectedVideo.height / rect.height;
    const px = Math.round((e.clientX - rect.left) * scaleX);
    const py = Math.round((e.clientY - rect.top) * scaleY);

    if (mode === 'calibrate') {
      if (imgPoints.length >= 6) return;
      const next = [...imgPoints, [px, py]];
      setImgPoints(next);
      if (next.length > groundPoints.length) {
        setGroundPoints([...groundPoints, [0, 0]]);
      }
    } else {
      setZonePoints([...zonePoints, [px, py]]);
    }
  }

  async function saveCalibration() {
    if (!selectedVideo || imgPoints.length < 4) {
      setError('Click at least 4 non-collinear ground points on the video frame first.');
      return;
    }
    setError(null);
    setCalibMsg(null);
    try {
      const res = await api.createCalibration({
        video_id: selectedVideo.id,
        version: `v${calibrations.length + 1}`,
        image_points: imgPoints,
        ground_points: groundPoints.slice(0, imgPoints.length),
      });
      setCalibrations([res, ...calibrations]);
      setCalibMsg(
        res.is_valid
          ? `Calibration valid (${res.quality_label}, ${res.reprojection_error_px?.toFixed(2)} px RMS).`
          : `Calibration rejected: ${res.notes}`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Calibration failed.');
    }
  }

  async function saveConflictZone() {
    if (!selectedVideo || zonePoints.length < 3) {
      setError('Click at least 3 polygon vertices on the video frame.');
      return;
    }
    setError(null);
    try {
      const validCalib = calibrations.find((c) => c.is_valid);
      const z = await api.createZone(
        { video_id: selectedVideo.id, name: zoneName, zone_type: 'pedestrian_crossing', polygon_image: zonePoints },
        validCalib?.id
      );
      setZones([z, ...zones]);
      setZonePoints([]);
      setCalibMsg(`Saved conflict zone "${z.name}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save conflict zone.');
    }
  }

  return (
    <div className="space-y-6">
      {error && <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300">{error}</div>}
      {calibMsg && <div className="p-3 rounded-xl bg-cyan-500/10 border border-cyan-500/30 text-xs text-cyan-200">{calibMsg}</div>}

      {/* Calibration & Zone Interactive Canvas */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 glass-panel rounded-2xl p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-white">Homography Calibration &amp; Conflict Zone</h2>
            <div className="flex gap-2 text-xs">
              <button
                type="button"
                onClick={() => setMode('calibrate')}
                className={`px-3 py-1.5 rounded-lg border ${
                  mode === 'calibrate' ? 'bg-cyan-500/20 text-cyan-300 border-cyan-400/40' : 'bg-slate-800 text-slate-300 border-slate-700'
                }`}
              >
                <Crosshair className="w-3.5 h-3.5 inline mr-1" /> Calibration Points
              </button>
              <button
                type="button"
                onClick={() => setMode('zone')}
                className={`px-3 py-1.5 rounded-lg border ${
                  mode === 'zone' ? 'bg-amber-500/20 text-amber-300 border-amber-400/40' : 'bg-slate-800 text-slate-300 border-slate-700'
                }`}
              >
                <Map className="w-3.5 h-3.5 inline mr-1" /> Draw Conflict Zone
              </button>
            </div>
          </div>

          {selectedVideo ? (
            <div className="relative">
              <img
                src={apiUrl(`/api/videos/${selectedVideo.id}/frame?frame_index=0`)}
                alt="Reference road frame"
                onClick={handleImageClick}
                className="w-full rounded-xl border border-slate-700 cursor-crosshair select-none"
              />
              {/* Overlay clicked points */}
              <svg
                viewBox={`0 0 ${selectedVideo.width} ${selectedVideo.height}`}
                className="absolute inset-0 w-full h-full pointer-events-none"
              >
                {zonePoints.length >= 2 && (
                  <polygon
                    points={zonePoints.map((p) => `${p[0]},${p[1]}`).join(' ')}
                    fill="rgba(245, 158, 11, 0.25)"
                    stroke="#f59e0b"
                    strokeWidth={3}
                  />
                )}
                {imgPoints.map((p, i) => (
                  <g key={i}>
                    <circle cx={p[0]} cy={p[1]} r={8} fill="#06b6d4" stroke="#ffffff" strokeWidth={2} />
                    <text x={p[0] + 10} y={p[1] - 6} fill="#ffffff" fontSize={18} fontWeight="bold">
                      P{i + 1}
                    </text>
                  </g>
                ))}
              </svg>
            </div>
          ) : (
            <p className="text-xs text-slate-400">Upload a video on Road Vision to calibrate its ground plane.</p>
          )}
        </div>

        <div className="lg:col-span-5 glass-panel rounded-2xl p-5 space-y-4">
          <div>
            <label className="block text-xs text-slate-300 mb-1">Active Video</label>
            <select
              value={selectedVideo?.id ?? ''}
              onChange={(e) => onSelectVideo(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white"
            >
              {videos.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.original_filename}
                </option>
              ))}
            </select>
          </div>

          {mode === 'calibrate' ? (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">4+ Non-Collinear Ground Points (m)</h3>
                <button
                  type="button"
                  onClick={() => setImgPoints([])}
                  className="text-xs text-slate-400 hover:text-white inline-flex items-center gap-1"
                >
                  <RotateCcw className="w-3 h-3" /> Reset
                </button>
              </div>
              <p className="text-xs text-slate-400">
                Click points on the frame image, then enter their real-world ground coordinates in metres (X, Y).
              </p>

              <div className="space-y-2 max-h-52 overflow-y-auto">
                {imgPoints.map((pt, idx) => (
                  <div key={idx} className="grid grid-cols-3 gap-2 items-center text-xs bg-slate-900/70 p-2 rounded-lg">
                    <span className="text-cyan-300 font-medium">P{idx + 1} ({pt[0]}, {pt[1]} px)</span>
                    <input
                      type="number"
                      step="0.5"
                      value={groundPoints[idx]?.[0] ?? 0}
                      onChange={(e) => {
                        const copy = [...groundPoints];
                        copy[idx] = [parseFloat(e.target.value) || 0, copy[idx]?.[1] ?? 0];
                        setGroundPoints(copy);
                      }}
                      className="px-2 py-1 rounded bg-slate-800 border border-slate-700 text-white"
                      aria-label={`Ground X metres for point ${idx + 1}`}
                    />
                    <input
                      type="number"
                      step="0.5"
                      value={groundPoints[idx]?.[1] ?? 0}
                      onChange={(e) => {
                        const copy = [...groundPoints];
                        copy[idx] = [copy[idx]?.[0] ?? 0, parseFloat(e.target.value) || 0];
                        setGroundPoints(copy);
                      }}
                      className="px-2 py-1 rounded bg-slate-800 border border-slate-700 text-white"
                      aria-label={`Ground Y metres for point ${idx + 1}`}
                    />
                  </div>
                ))}
              </div>

              <button
                type="button"
                onClick={saveCalibration}
                disabled={imgPoints.length < 4}
                className="w-full py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 disabled:opacity-50 text-slate-950 font-semibold text-xs"
              >
                Compute &amp; Validate Homography ({imgPoints.length}/4+ points)
              </button>

              {calibrations.length > 0 && (
                <div className="pt-2 border-t border-slate-800 space-y-1.5 text-xs">
                  {calibrations.slice(0, 3).map((c) => (
                    <div key={c.id} className="flex items-center justify-between text-slate-300">
                      <span>{c.version} ({c.quality_label})</span>
                      <span className={c.is_valid ? 'text-emerald-400' : 'text-red-400'}>
                        {c.is_valid ? `${c.reprojection_error_px?.toFixed(2)} px RMS` : 'Invalid'}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-white">Conflict Zone Polygon</h3>
              <input
                type="text"
                value={zoneName}
                onChange={(e) => setZoneName(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white"
              />
              <p className="text-xs text-slate-400">
                Click {zonePoints.length} vertices on the image (minimum 3) to define the pedestrian crossing or merge zone for PET analysis.
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={saveConflictZone}
                  disabled={zonePoints.length < 3}
                  className="flex-1 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 font-semibold text-xs"
                >
                  Save Conflict Zone
                </button>
                <button
                  type="button"
                  onClick={() => setZonePoints([])}
                  className="px-3 py-2 rounded-xl bg-slate-800 text-slate-300 text-xs"
                >
                  Clear
                </button>
              </div>
              {zones.map((z) => (
                <div key={z.id} className="text-xs text-slate-300 flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-teal-400" />
                  <span>{z.name} ({z.polygon_image.length} vertices)</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Persistent ByteTrack Table */}
      <div className="analysis-surface rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-slate-900">ByteTrack Persistent Object Tracks</h3>
            <p className="text-xs text-slate-500">
              Speed (km/h = m/s × 3.6) is displayed ONLY when valid homography calibration was attached to the analysis.
            </p>
          </div>
          <select
            value={selectedAnalysisId}
            onChange={(e) => setSelectedAnalysisId(e.target.value)}
            className="px-3 py-1.5 rounded-lg bg-slate-100 border border-slate-300 text-xs text-slate-800"
          >
            {completedForVideo.length === 0 && <option value="">No completed analysis</option>}
            {completedForVideo.map((a) => (
              <option key={a.id} value={a.id}>
                Analysis {a.id.slice(0, 8)} ({a.is_calibrated ? 'Calibrated' : 'Uncalibrated'})
              </option>
            ))}
          </select>
        </div>

        {tracks.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 uppercase">
                  <th className="py-2 pr-3">Track ID</th>
                  <th className="py-2 pr-3">Class</th>
                  <th className="py-2 pr-3">Avg Conf</th>
                  <th className="py-2 pr-3">Frames</th>
                  <th className="py-2 pr-3">Missing</th>
                  <th className="py-2 pr-3">Quality</th>
                  <th className="py-2 pr-3">Occlusion</th>
                  <th className="py-2 pr-3">Peak Speed</th>
                </tr>
              </thead>
              <tbody>
                {tracks.map((t) => (
                  <tr key={t.id} className="border-b border-slate-100">
                    <td className="py-2 pr-3 font-semibold text-slate-900">#{t.tracker_track_id}</td>
                    <td className="py-2 pr-3 capitalize">{t.class_name}</td>
                    <td className="py-2 pr-3">{t.avg_confidence.toFixed(2)}</td>
                    <td className="py-2 pr-3">{t.first_frame}–{t.last_frame} ({t.frame_count})</td>
                    <td className="py-2 pr-3">{t.missing_frames}</td>
                    <td className="py-2 pr-3">{t.quality_score.toFixed(2)}</td>
                    <td className="py-2 pr-3">
                      {t.occlusion_flag ? (
                        <span className="inline-flex items-center gap-1 text-amber-700 font-medium">
                          <ShieldAlert className="w-3.5 h-3.5" /> Yes
                        </span>
                      ) : (
                        'No'
                      )}
                    </td>
                    <td className="py-2 pr-3 font-medium">
                      {t.speed_calibrated && t.max_speed_kmh !== null
                        ? `${t.max_speed_kmh.toFixed(1)} km/h`
                        : 'Uncalibrated'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-xs text-slate-500">Run a video analysis to inspect persistent ByteTrack trajectories.</p>
        )}
      </div>
    </div>
  );
};
