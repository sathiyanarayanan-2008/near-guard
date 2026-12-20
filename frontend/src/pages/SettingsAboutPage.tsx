import React, { useState } from 'react';
import { CheckCircle2, Lock, Shield, Users, XCircle } from 'lucide-react';
import { api, getAuthToken, setAuthToken } from '../services/api';
import type { DependencyStatus, HealthResponse, SystemDependenciesResponse } from '../types/api';

interface SettingsAboutPageProps {
  health: HealthResponse | null;
  deps: SystemDependenciesResponse | null;
  onRefreshDeps: () => Promise<void>;
}

export const SettingsAboutPage: React.FC<SettingsAboutPageProps> = ({
  health,
  deps,
  onRefreshDeps,
}) => {
  const [username, setUsername] = useState('reviewer');
  const [password, setPassword] = useState('');
  const [authMsg, setAuthMsg] = useState<string | null>(null);
  const [hasToken, setHasToken] = useState(!!getAuthToken());

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setAuthMsg(null);
    try {
      const res = await api.login(username, password);
      setAuthToken(res.access_token);
      setHasToken(true);
      setAuthMsg(`Signed in as ${res.username} (${res.role}).`);
    } catch (err) {
      setAuthMsg(err instanceof Error ? err.message : 'Sign-in failed.');
    }
  }

  function handleLogout() {
    setAuthToken(null);
    setHasToken(false);
    setAuthMsg('Signed out.');
  }

  const depList: DependencyStatus[] = deps
    ? [deps.opencv, deps.yolo_model, deps.sumo, deps.traci, deps.database, deps.face_plate_redaction]
    : [];

  return (
    <div className="space-y-6">
      {/* Dependency Health Matrix */}
      <div className="glass-panel rounded-2xl p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-white">Runtime Dependency Health Checks</h2>
          <button
            type="button"
            onClick={onRefreshDeps}
            className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-cyan-300 border border-slate-700"
          >
            Re-check Dependencies
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {depList.map((d) => (
            <div key={d.name} className="p-3.5 rounded-xl bg-slate-900/70 border border-slate-800 space-y-1 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-white flex items-center gap-1.5">
                  {d.available ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                  ) : (
                    <XCircle className="w-4 h-4 text-red-400" />
                  )}
                  {d.name}
                </span>
                <span className="text-slate-400">{d.version ?? (d.available ? 'Ready' : 'Unavailable')}</span>
              </div>
              <p className="text-slate-300">{d.details}</p>
              {d.setup_hint && <p className="text-amber-300">Setup: {d.setup_hint}</p>}
            </div>
          ))}
        </div>
      </div>

      {/* Authentication & Security */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="analysis-surface rounded-2xl p-5 space-y-3 text-xs">
          <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <Lock className="w-4 h-4 text-cyan-700" /> Access Control &amp; Reviewer Auth
          </h3>
          <p className="text-slate-600">
            Current mode: <strong>{health?.local_demo_mode ? 'Local Demo Mode (Reviewer Auto-Access)' : 'Protected JWT Mode'}</strong>.
            For non-local deployments, set <code>LOCAL_DEMO_MODE=false</code> and sign in below.
          </p>
          {authMsg && <div className="p-2 rounded bg-cyan-50 text-cyan-800">{authMsg}</div>}
          {hasToken ? (
            <button
              type="button"
              onClick={handleLogout}
              className="px-4 py-2 rounded-lg bg-slate-900 text-white font-medium"
            >
              Sign Out
            </button>
          ) : (
            <form onSubmit={handleLogin} className="space-y-2">
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Username"
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Password"
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
              <button type="submit" className="px-4 py-2 rounded-lg bg-slate-900 text-white font-semibold">
                Sign In
              </button>
            </form>
          )}
        </div>

        {/* Team & Hackathon Credits */}
        <div className="glass-panel rounded-2xl p-5 space-y-3 text-xs">
          <h3 className="text-base font-semibold text-white flex items-center gap-2">
            <Users className="w-4 h-4 text-teal-400" /> Team Hackers — IIT Madras Road Safety Hackathon 2027
          </h3>
          <div className="space-y-1 text-slate-300">
            <div><strong>Institution:</strong> Easwari Engineering College (Second Year, B.Tech Information Technology)</div>
            <div><strong>Team Leader:</strong> Sathiya Narayanan V S</div>
            <div><strong>Members:</strong> Varnika Sri S, Gokul J, Sindhiya Sridharan</div>
            <div><strong>Theme:</strong> Protecting Two-Wheeler Riders and Pedestrians</div>
          </div>
          <div className="pt-2 border-t border-slate-800 text-slate-400 flex items-start gap-2">
            <Shield className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
            <span>
              Advisory road safety research prototype only. Not a certified collision-avoidance or automatic
              traffic-control system. Credits: Ultralytics YOLOv8, ByteTrack, OpenCV, Eclipse SUMO &amp; TraCI, Leaflet/OSM.
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
