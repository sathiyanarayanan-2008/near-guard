import React, { useEffect, useState } from 'react';
import { MapContainer, Marker, Popup, TileLayer } from 'react-leaflet';
import L from 'leaflet';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { MapPin, Plus } from 'lucide-react';
import { api, apiUrl } from '../services/api';
import type { HotspotsResponse, VideoUpload } from '../types/api';

// Fix default Leaflet marker icon paths in Vite builds
const markerIcon = L.divIcon({
  className: 'custom-site-pin',
  html: '<div style="width:14px;height:14px;border-radius:9999px;background:#06b6d4;border:2px solid #ffffff;box-shadow:0 0 8px rgba(6,182,212,0.8)"></div>',
  iconSize: [14, 14],
  iconAnchor: [7, 7],
});

interface SafetyHotspotsPageProps {
  videos: VideoUpload[];
}

export const SafetyHotspotsPage: React.FC<SafetyHotspotsPageProps> = ({ videos }) => {
  const [cameraFilter, setCameraFilter] = useState('');
  const [hotspots, setHotspots] = useState<HotspotsResponse | null>(null);
  const [viewMode, setViewMode] = useState<'image' | 'geo'>('image');
  const [tileOffline, setTileOffline] = useState(false);

  // Register verified GPS site form
  const [siteName, setSiteName] = useState('');
  const [siteCity, setSiteCity] = useState('Chennai');
  const [lat, setLat] = useState('13.0068');
  const [lng, setLng] = useState('80.2206');
  const [verifiedCheck, setVerifiedCheck] = useState(false);
  const [siteMsg, setSiteMsg] = useState<string | null>(null);
  const [siteError, setSiteError] = useState<string | null>(null);

  async function loadHotspots(cam = cameraFilter) {
    const res = await api.getHotspots(cam ? { camera_identifier: cam } : undefined);
    setHotspots(res);
  }

  useEffect(() => {
    loadHotspots().catch(() => {});
  }, [cameraFilter]);

  async function handleAddSite(e: React.FormEvent) {
    e.preventDefault();
    if (!siteName.trim() || !verifiedCheck) return;
    setSiteError(null);
    setSiteMsg(null);
    try {
      await api.createSite({
        name: siteName.trim(),
        city: siteCity.trim(),
        latitude: parseFloat(lat),
        longitude: parseFloat(lng),
        coordinates_verified: verifiedCheck,
      });
      setSiteName('');
      setSiteMsg('Registered verified camera site.');
      await loadHotspots();
    } catch (err) {
      setSiteError(err instanceof Error ? err.message : 'Failed to register site.');
    }
  }

  const activeVideo = videos.find((v) => !cameraFilter || v.camera_identifier === cameraFilter) ?? videos[0] ?? null;

  const riskChartData = Object.entries(hotspots?.risk_distribution ?? {}).map(([name, value]) => ({
    name,
    value,
  }));
  const catChartData = Object.entries(hotspots?.interaction_categories ?? {}).map(([name, value]) => ({
    name: name.replace('_', ' '),
    value,
  }));

  return (
    <div className="space-y-6">
      {/* Filter & Exposure KPI Header */}
      <div className="glass-panel rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-300">
            Camera Filter:
            <select
              value={cameraFilter}
              onChange={(e) => setCameraFilter(e.target.value)}
              className="ml-2 px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white"
            >
              <option value="">All Cameras</option>
              {(hotspots?.cameras ?? []).map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>
          <div className="flex rounded-lg overflow-hidden border border-slate-700 text-xs">
            <button
              type="button"
              onClick={() => setViewMode('image')}
              className={`px-3 py-1.5 ${viewMode === 'image' ? 'bg-cyan-500 text-slate-950 font-semibold' : 'bg-slate-900 text-slate-300'}`}
            >
              Image-Space Hotspots
            </button>
            <button
              type="button"
              onClick={() => setViewMode('geo')}
              className={`px-3 py-1.5 ${viewMode === 'geo' ? 'bg-cyan-500 text-slate-950 font-semibold' : 'bg-slate-900 text-slate-300'}`}
            >
              Geographic Sites (Verified GPS)
            </button>
          </div>
        </div>

        <div className="text-right text-xs">
          <div className="text-slate-400">Exposure-Normalized Severe Conflict Rate</div>
          <div className="text-lg font-bold text-cyan-300">
            {hotspots?.severe_conflict_rate_per_1000 !== null && hotspots?.severe_conflict_rate_per_1000 !== undefined
              ? `${hotspots.severe_conflict_rate_per_1000} / 1,000 interactions`
              : hotspots?.rate_status ?? 'Insufficient data'}
          </div>
          <div className="text-[11px] text-slate-400">
            {hotspots?.confirmed_severe_conflicts ?? 0} confirmed severe / {hotspots?.total_relevant_interactions ?? 0} relevant interactions
          </div>
        </div>
      </div>

      {/* Main Hotspot View */}
      {viewMode === 'image' ? (
        <div className="glass-panel rounded-2xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-white">Image-Space Conflict Hotspot Overlay</h2>
            <span className="text-xs text-slate-400">
              {hotspots?.image_space_points?.length ?? 0} mapped event point(s) in camera pixel space
            </span>
          </div>

          {activeVideo ? (
            <div className="relative max-w-3xl">
              <img
                src={apiUrl(`/api/videos/${activeVideo.id}/frame?frame_index=0`)}
                alt="Video reference frame for hotspots"
                className="w-full rounded-xl border border-slate-700"
              />
              <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 w-full h-full pointer-events-none">
                {(hotspots?.image_space_points ?? []).map((pt) => {
                  const color =
                    pt.risk_level === 'High' ? '#ef4444' : pt.risk_level === 'Moderate' ? '#f59e0b' : '#10b981';
                  return (
                    <g key={pt.event_id}>
                      <circle cx={pt.x_norm * 100} cy={pt.y_norm * 100} r={4.5} fill={color} fillOpacity={0.35} />
                      <circle cx={pt.x_norm * 100} cy={pt.y_norm * 100} r={1.8} fill={color} stroke="#ffffff" strokeWidth={0.5} />
                    </g>
                  );
                })}
              </svg>
            </div>
          ) : (
            <p className="text-xs text-slate-400">Upload and analyze a road video to view image-space conflict hotspots.</p>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-8 glass-panel rounded-2xl p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-white flex items-center gap-2">
                <MapPin className="w-4 h-4 text-cyan-400" /> Verified Road Site Locations (OpenStreetMap)
              </h2>
              <span className="text-xs text-slate-400">{hotspots?.geographic_sites?.length ?? 0} verified site(s)</span>
            </div>
            <p className="text-xs text-slate-400">{hotspots?.geo_note}</p>

            {tileOffline ? (
              <div className="h-72 rounded-xl bg-slate-900 border border-slate-700 flex flex-col items-center justify-center p-4 text-center text-xs text-slate-300">
                <p className="font-semibold mb-1">OpenStreetMap tiles unreachable offline</p>
                <p className="text-slate-400">
                  Verified coordinates registered:{' '}
                  {(hotspots?.geographic_sites ?? []).map((s) => `${s.name} (${s.latitude}, ${s.longitude})`).join('; ') || 'None'}
                </p>
              </div>
            ) : (
              <div className="h-72 rounded-xl overflow-hidden border border-slate-700">
                <MapContainer center={[13.0068, 80.2206]} zoom={12} style={{ height: '100%', width: '100%' }}>
                  <TileLayer
                    attribution="&copy; OpenStreetMap contributors"
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                    eventHandlers={{ tileerror: () => setTileOffline(true) }}
                  />
                  {(hotspots?.geographic_sites ?? []).map((s) => (
                    <Marker key={s.site_id} position={[s.latitude, s.longitude]} icon={markerIcon}>
                      <Popup>
                        <strong>{s.name}</strong>
                        <br />
                        {s.city || ''} ({s.latitude.toFixed(4)}, {s.longitude.toFixed(4)})
                      </Popup>
                    </Marker>
                  ))}
                </MapContainer>
              </div>
            )}
          </div>

          <form onSubmit={handleAddSite} className="lg:col-span-4 glass-panel rounded-2xl p-5 space-y-3 text-xs">
            <h3 className="text-sm font-semibold text-white flex items-center gap-1.5">
              <Plus className="w-4 h-4 text-teal-400" /> Register Verified GPS Site
            </h3>
            {siteMsg && <div className="text-emerald-300">{siteMsg}</div>}
            {siteError && <div className="text-red-300">{siteError}</div>}
            <input
              type="text"
              placeholder="Site name (e.g., Guindy Junction)"
              value={siteName}
              onChange={(e) => setSiteName(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
              required
            />
            <input
              type="text"
              placeholder="City"
              value={siteCity}
              onChange={(e) => setSiteCity(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
            />
            <div className="grid grid-cols-2 gap-2">
              <input
                type="number"
                step="0.0001"
                value={lat}
                onChange={(e) => setLat(e.target.value)}
                className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
                placeholder="Latitude"
              />
              <input
                type="number"
                step="0.0001"
                value={lng}
                onChange={(e) => setLng(e.target.value)}
                className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
                placeholder="Longitude"
              />
            </div>
            <label className="flex items-center gap-2 text-slate-300">
              <input
                type="checkbox"
                checked={verifiedCheck}
                onChange={(e) => setVerifiedCheck(e.target.checked)}
                required
              />
              Confirm these GPS coordinates are physically measured/supplied
            </label>
            <button
              type="submit"
              className="w-full py-2 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 font-semibold"
            >
              Add Verified Site
            </button>
          </form>
        </div>
      )}

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="analysis-surface rounded-2xl p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-3">Risk Distribution</h3>
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={riskChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="value" fill="#ef4444" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="analysis-surface rounded-2xl p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-3">Road-User Interaction Categories</h3>
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={catChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="value" fill="#0891b2" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="analysis-surface rounded-2xl p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-3">Conflict Trend Over Clip Time</h3>
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={hotspots?.time_trends ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="bucket_sec" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Line type="monotone" dataKey="events" stroke="#f59e0b" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
};
