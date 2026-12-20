import React, { useEffect, useRef, useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { AlertCircle, Download, Play, Square, Upload } from 'lucide-react';
import { api, apiUrl } from '../services/api';
import type { AnalysisJob, Calibration, ConflictZone, RiskThresholdsConfig, VideoUpload } from '../types/api';

interface RoadVisionPageProps {
  videos: VideoUpload[];
  analyses: AnalysisJob[];
  selectedVideoId: string | null;
  onSelectVideo: (id: string) => void;
  onRefresh: () => Promise<void>;
  defaultThresholds: RiskThresholdsConfig;
}

export const RoadVisionPage: React.FC<RoadVisionPageProps> = ({
  videos,
  analyses,
  selectedVideoId,
  onSelectVideo,
  onRefresh,
  defaultThresholds,
}) => {
  const [file, setFile] = useState<File | null>(null);
  const [cameraIdentifier, setCameraIdentifier] = useState('CAM-01');
  const [siteLabel, setSiteLabel] = useState('Guindy Urban Crossing');
  const [sourceType, setSourceType] = useState<'recorded_video' | 'synthetic_test'>('recorded_video');
  const [uploading, setUploading] = useState(false);
  const [confidenceThreshold, setConfidenceThreshold] = useState(0.35);
  const [calibrations, setCalibrations] = useState<Calibration[]>([]);
  const [zones, setZones] = useState<ConflictZone[]>([]);
  const [selectedCalibId, setSelectedCalibId] = useState<string>('');
  const [selectedZoneId, setSelectedZoneId] = useState<string>('');
  const [activeJob, setActiveJob] = useState<AnalysisJob | null>(null);
  const [keyframes, setKeyframes] = useState<string[]>([]);
  const [kfIndex, setKfIndex] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const selectedVideo = videos.find((v) => v.id === selectedVideoId) ?? videos[0] ?? null;
  const videoAnalyses = analyses.filter((a) => !selectedVideo || a.video_id === selectedVideo.id);
  const latestJob = activeJob && activeJob.video_id === selectedVideo?.id ? activeJob : videoAnalyses[0] ?? null;

  useEffect(() => {
    if (!selectedVideo) return;
    api.listCalibrations(selectedVideo.id).then((cals) => {
      setCalibrations(cals);
      const valid = cals.find((c) => c.is_valid);
      setSelectedCalibId(valid ? valid.id : '');
    }).catch(() => {});
    api.listZones(selectedVideo.id).then((zs) => {
      setZones(zs);
      setSelectedZoneId(zs[0]?.id ?? '');
    }).catch(() => {});
  }, [selectedVideo?.id]);

  // Poll running/queued job
  useEffect(() => {
    if (!latestJob || !['queued', 'running'].includes(latestJob.status)) return;
    const timer = setInterval(async () => {
      try {
        const prog = await api.getAnalysisProgress(latestJob.id);
        setActiveJob(prog);
        if (!['queued', 'running'].includes(prog.status)) {
          clearInterval(timer);
          await onRefresh();
        }
      } catch {
        clearInterval(timer);
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [latestJob?.id, latestJob?.status]);

  useEffect(() => {
    if (!latestJob || latestJob.status !== 'completed') {
      setKeyframes([]);
      return;
    }
    api.getKeyframes(latestJob.id).then((res) => {
      setKeyframes(res.keyframes);
      setKfIndex(0);
    }).catch(() => {});
  }, [latestJob?.id, latestJob?.status]);

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!file) {
      setError('Select an MP4, AVI, or MOV road video first.');
      return;
    }
    setError(null);
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('camera_identifier', cameraIdentifier);
      fd.append('site_label', siteLabel);
      fd.append('source_type', sourceType);
      const uploaded = await api.uploadVideo(fd);
      onSelectVideo(uploaded.id);
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed.');
    } finally {
      setUploading(false);
    }
  }

  async function handleStartAnalysis() {
    if (!selectedVideo) return;
    setError(null);
    try {
      const job = await api.startAnalysis({
        video_id: selectedVideo.id,
        calibration_id: selectedCalibId || null,
        conflict_zone_id: selectedZoneId || null,
        confidence_threshold: confidenceThreshold,
        risk_thresholds: defaultThresholds,
      });
      setActiveJob(job);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start analysis.');
    }
  }

  async function handleCancel() {
    if (!latestJob) return;
    try {
      const res = await api.cancelAnalysis(latestJob.id);
      setActiveJob(res);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Cancel failed.');
    }
  }

  const classChartData = Object.entries(latestJob?.class_distribution ?? {}).map(([name, count]) => ({
    name,
    count,
  }));

  return (
    <div className="space-y-6">
      {error && (
        <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-sm text-red-300 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Upload Form */}
        <form onSubmit={handleUpload} className="lg:col-span-5 glass-panel rounded-2xl p-5 space-y-4">
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Upload className="w-4 h-4 text-cyan-400" /> Upload Authorized Road Footage
          </h2>

          <div>
            <label className="block text-xs text-slate-300 mb-1">Video File (.mp4, .avi, .mov)</label>
            <input
              ref={fileInputRef}
              type="file"
              accept=".mp4,.avi,.mov,video/mp4,video/x-msvideo,video/quicktime"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="w-full text-xs text-slate-300 file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:bg-cyan-500/20 file:text-cyan-300 hover:file:bg-cyan-500/30"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-slate-300 mb-1">Camera ID</label>
              <input
                type="text"
                value={cameraIdentifier}
                onChange={(e) => setCameraIdentifier(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-300 mb-1">Source Classification</label>
              <select
                value={sourceType}
                onChange={(e) => setSourceType(e.target.value as 'recorded_video' | 'synthetic_test')}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white"
              >
                <option value="recorded_video">Recorded Road Footage</option>
                <option value="synthetic_test">Synthetic Test Clip</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs text-slate-300 mb-1">Site Description</label>
            <input
              type="text"
              value={siteLabel}
              onChange={(e) => setSiteLabel(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white"
            />
          </div>

          <button
            type="submit"
            disabled={uploading}
            className="w-full py-2.5 rounded-xl bg-cyan-500 hover:bg-cyan-400 disabled:opacity-50 text-slate-950 font-semibold text-sm transition"
          >
            {uploading ? 'Validating & Uploading...' : 'Upload Video'}
          </button>
        </form>

        {/* Analysis Launcher */}
        <div className="lg:col-span-7 glass-panel rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-base font-semibold text-white">YOLOv8 + ByteTrack Inference Pipeline</h2>
            {selectedVideo && (
              <span
                className={`px-2.5 py-0.5 rounded-full text-xs font-medium ${
                  selectedVideo.source_type === 'synthetic_test'
                    ? 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                    : 'bg-teal-500/20 text-teal-300 border border-teal-500/30'
                }`}
              >
                {selectedVideo.source_type === 'synthetic_test' ? 'Synthetic Test Data' : 'Recorded Video'}
              </span>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-slate-300 mb-1">Select Video Clip</label>
              <select
                value={selectedVideo?.id ?? ''}
                onChange={(e) => onSelectVideo(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white"
              >
                {videos.length === 0 && <option value="">No videos uploaded yet</option>}
                {videos.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.original_filename} ({v.camera_identifier} • {v.duration_seconds.toFixed(1)}s)
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs text-slate-300 mb-1">
                Detection Confidence Threshold: {confidenceThreshold.toFixed(2)}
              </label>
              <input
                type="range"
                min={0.15}
                max={0.85}
                step={0.05}
                value={confidenceThreshold}
                onChange={(e) => setConfidenceThreshold(parseFloat(e.target.value))}
                className="w-full accent-cyan-400"
              />
            </div>

            <div>
              <label className="block text-xs text-slate-300 mb-1">Camera Calibration</label>
              <select
                value={selectedCalibId}
                onChange={(e) => setSelectedCalibId(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white"
              >
                <option value="">Uncalibrated (image-space only)</option>
                {calibrations
                  .filter((c) => c.is_valid)
                  .map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.version} — {c.quality_label} ({c.reprojection_error_px?.toFixed(2)} px RMS)
                    </option>
                  ))}
              </select>
            </div>

            <div>
              <label className="block text-xs text-slate-300 mb-1">Conflict Zone Polygon</label>
              <select
                value={selectedZoneId}
                onChange={(e) => setSelectedZoneId(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white"
              >
                <option value="">Default central crossing polygon</option>
                {zones.map((z) => (
                  <option key={z.id} value={z.id}>
                    {z.name} ({z.zone_type})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {selectedVideo && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs bg-slate-900/60 p-3 rounded-xl border border-slate-800">
              <div><span className="text-slate-400">Resolution:</span> {selectedVideo.width}×{selectedVideo.height}</div>
              <div><span className="text-slate-400">FPS:</span> {selectedVideo.fps}</div>
              <div><span className="text-slate-400">Frames:</span> {selectedVideo.frame_count}</div>
              <div><span className="text-slate-400">Duration:</span> {selectedVideo.duration_seconds}s</div>
            </div>
          )}

          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              disabled={!selectedVideo || ['queued', 'running'].includes(latestJob?.status ?? '')}
              onClick={handleStartAnalysis}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-teal-500 hover:bg-teal-400 disabled:opacity-50 text-slate-950 font-semibold text-sm"
            >
              <Play className="w-4 h-4" /> Run Real CV &amp; Near-Miss Analysis
            </button>
            {latestJob && ['queued', 'running'].includes(latestJob.status) && (
              <button
                type="button"
                onClick={handleCancel}
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-red-500/20 hover:bg-red-500/30 text-red-300 border border-red-500/40 text-sm"
              >
                <Square className="w-4 h-4" /> Cancel Job
              </button>
            )}
          </div>

          {/* Progress & Status */}
          {latestJob && (
            <div className="space-y-2 pt-2 border-t border-slate-800">
              <div className="flex items-center justify-between text-xs">
                <span>
                  Job Status:{' '}
                  <strong
                    className={
                      latestJob.status === 'completed'
                        ? 'text-emerald-400'
                        : latestJob.status === 'failed'
                        ? 'text-red-400'
                        : latestJob.status === 'cancelled'
                        ? 'text-amber-400'
                        : 'text-cyan-400'
                    }
                  >
                    {latestJob.status.toUpperCase()}
                  </strong>
                </span>
                <span className="text-slate-400">
                  {latestJob.processed_frames} / {latestJob.total_frames} frames ({latestJob.progress_pct}%) •{' '}
                  {latestJob.processing_fps ?? 0} FPS
                </span>
              </div>
              <div className="w-full h-2 rounded-full bg-slate-800 overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-cyan-400 to-teal-400 transition-all"
                  style={{ width: `${latestJob.progress_pct}%` }}
                />
              </div>
              {latestJob.error_message && (
                <div className="text-xs text-red-300 bg-red-500/10 p-2.5 rounded-lg border border-red-500/30">
                  {latestJob.error_message}
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Annotated Playback & Detection Counts */}
      {latestJob && latestJob.status === 'completed' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-7 glass-panel rounded-2xl p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-base font-semibold text-white">Annotated Frame Playback</h3>
              {latestJob.annotated_video_path && (
                <a
                  href={apiUrl(`/api/analyses/${latestJob.id}/annotated-video`)}
                  className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-cyan-300 border border-slate-700"
                >
                  <Download className="w-3.5 h-3.5" /> Download Annotated MP4
                </a>
              )}
            </div>

            {keyframes.length > 0 ? (
              <div className="space-y-3">
                <img
                  src={apiUrl(`/api/analyses/${latestJob.id}/keyframes/${keyframes[kfIndex]}`)}
                  alt="Annotated detection frame"
                  className="w-full rounded-xl border border-slate-800 bg-black max-h-96 object-contain"
                />
                <div className="flex items-center gap-3 text-xs text-slate-300">
                  <span>Keyframe {kfIndex + 1} / {keyframes.length}</span>
                  <input
                    type="range"
                    min={0}
                    max={Math.max(0, keyframes.length - 1)}
                    value={kfIndex}
                    onChange={(e) => setKfIndex(parseInt(e.target.value, 10))}
                    className="flex-1 accent-cyan-400"
                  />
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-400">No annotated keyframes stored for this job.</p>
            )}
          </div>

          <div className="lg:col-span-5 analysis-surface rounded-2xl p-5 space-y-4">
            <h3 className="text-base font-bold text-slate-900">Real Detection Distribution</h3>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                <div className="text-slate-500">Total Detections</div>
                <div className="text-xl font-bold text-slate-900">{latestJob.detection_counts?.total_detections ?? 0}</div>
              </div>
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                <div className="text-slate-500">Persistent Tracks</div>
                <div className="text-xl font-bold text-slate-900">{latestJob.detection_counts?.unique_tracks ?? 0}</div>
              </div>
            </div>

            {classChartData.length > 0 ? (
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={classChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                    <YAxis tick={{ fontSize: 12 }} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#0891b2" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="text-xs text-slate-500">
                No objects detected above confidence threshold {latestJob.confidence_threshold.toFixed(2)}.
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
