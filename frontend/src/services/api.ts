import type {
  AnalysisJob,
  BenchmarkRun,
  Calibration,
  ConflictZone,
  DashboardSummary,
  HealthResponse,
  HotspotsResponse,
  NearMissEvent,
  ObjectTrack,
  RiskThresholdsConfig,
  RoadSite,
  SimulationRun,
  SystemDependenciesResponse,
  VideoUpload,
} from '../types/api';

const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '');
const TOKEN_KEY = 'nearguard_auth_token';

export function getAuthToken(): string | null {
  try {
    return typeof localStorage !== 'undefined' && typeof localStorage.getItem === 'function'
      ? localStorage.getItem(TOKEN_KEY)
      : null;
  } catch {
    return null;
  }
}

export function setAuthToken(token: string | null): void {
  try {
    if (typeof localStorage === 'undefined' || typeof localStorage.setItem !== 'function') return;
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
  } catch {
    // ignore in restricted environments
  }
}

export function apiUrl(path: string): string {
  return `${BASE_URL}${path}`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers || {});
  const token = getAuthToken();
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (!(init?.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(apiUrl(path), { ...init, headers });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (err?.detail) {
        msg = typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail);
      }
    } catch {
      // keep status text
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<HealthResponse>('/api/health'),
  dependencies: () => request<SystemDependenciesResponse>('/api/system/dependencies'),
  login: (username: string, password: string) =>
    request<{ access_token: string; username: string; role: string }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  dashboardSummary: () => request<DashboardSummary>('/api/dashboard/summary'),

  listSites: () => request<RoadSite[]>('/api/sites'),
  createSite: (payload: Partial<RoadSite>) =>
    request<RoadSite>('/api/sites', { method: 'POST', body: JSON.stringify(payload) }),

  listVideos: () => request<VideoUpload[]>('/api/videos'),
  uploadVideo: (formData: FormData) =>
    request<VideoUpload>('/api/videos/upload', { method: 'POST', body: formData }),

  listCalibrations: (videoId?: string) =>
    request<Calibration[]>(videoId ? `/api/calibrations?video_id=${encodeURIComponent(videoId)}` : '/api/calibrations'),
  createCalibration: (payload: {
    video_id: string;
    version?: string;
    image_points: number[][];
    ground_points: number[][];
    notes?: string;
  }) => request<Calibration>('/api/calibrations', { method: 'POST', body: JSON.stringify(payload) }),

  listZones: (videoId?: string) =>
    request<ConflictZone[]>(videoId ? `/api/conflict-zones?video_id=${encodeURIComponent(videoId)}` : '/api/conflict-zones'),
  createZone: (
    payload: { video_id: string; name: string; zone_type: string; polygon_image: number[][] },
    calibrationId?: string
  ) =>
    request<ConflictZone>(
      calibrationId ? `/api/conflict-zones?calibration_id=${encodeURIComponent(calibrationId)}` : '/api/conflict-zones',
      { method: 'POST', body: JSON.stringify(payload) }
    ),

  listAnalyses: (videoId?: string) =>
    request<AnalysisJob[]>(videoId ? `/api/analyses?video_id=${encodeURIComponent(videoId)}` : '/api/analyses'),
  startAnalysis: (payload: {
    video_id: string;
    calibration_id?: string | null;
    conflict_zone_id?: string | null;
    confidence_threshold: number;
    risk_thresholds: RiskThresholdsConfig;
  }) => request<AnalysisJob>('/api/analyses', { method: 'POST', body: JSON.stringify(payload) }),
  getAnalysisProgress: (id: string) => request<AnalysisJob>(`/api/analyses/${id}/progress`),
  cancelAnalysis: (id: string) => request<AnalysisJob>(`/api/analyses/${id}/cancel`, { method: 'POST' }),
  deleteAnalysis: (id: string) => request<{ status: string }>(`/api/analyses/${id}`, { method: 'DELETE' }),
  getTracks: (analysisId: string, includeObservations = false) =>
    request<ObjectTrack[]>(`/api/analyses/${analysisId}/tracks?include_observations=${includeObservations}`),
  getKeyframes: (analysisId: string) =>
    request<{ analysis_id: string; keyframes: string[] }>(`/api/analyses/${analysisId}/keyframes`),
  getSensitivity: (analysisId: string) =>
    request<{
      analysis_id: string;
      event_count: number;
      variants: Array<{ variant: string; ttc_high_sec: number; pet_high_sec: number; counts: Record<string, number> }>;
      disclaimer: string;
    }>(`/api/analyses/${analysisId}/sensitivity`),

  listEvents: (params?: { review_status?: string; risk_level?: string; analysis_id?: string }) => {
    const sp = new URLSearchParams();
    if (params?.review_status) sp.set('review_status', params.review_status);
    if (params?.risk_level) sp.set('risk_level', params.risk_level);
    if (params?.analysis_id) sp.set('analysis_id', params.analysis_id);
    const qs = sp.toString();
    return request<NearMissEvent[]>(qs ? `/api/events?${qs}` : '/api/events');
  },
  reviewEvent: (
    eventId: string,
    payload: {
      review_status: string;
      corrected_risk_level?: string | null;
      reviewer_notes?: string;
      reviewer_name?: string;
    }
  ) => request<NearMissEvent>(`/api/events/${eventId}/review`, { method: 'PATCH', body: JSON.stringify(payload) }),

  getHotspots: (params?: { camera_identifier?: string; analysis_id?: string }) => {
    const sp = new URLSearchParams();
    if (params?.camera_identifier) sp.set('camera_identifier', params.camera_identifier);
    if (params?.analysis_id) sp.set('analysis_id', params.analysis_id);
    const qs = sp.toString();
    return request<HotspotsResponse>(qs ? `/api/hotspots?${qs}` : '/api/hotspots');
  },

  listSimulations: () => request<SimulationRun[]>('/api/simulations'),
  runSimulationPair: (payload: {
    approach_speed_baseline_kmh: number;
    approach_speed_intervention_kmh: number;
    vehicle_demand_vph: number;
    motorcycle_share: number;
    pedestrian_demand_pph: number;
    seeds: number[];
    duration_sec: number;
    include_crossing_protection: boolean;
  }) => request<{ runs: SimulationRun[]; disclaimer: string }>('/api/simulations/compare-pair', {
    method: 'POST',
    body: JSON.stringify(payload),
  }),

  listBenchmarks: () => request<BenchmarkRun[]>('/api/benchmarks'),
  runBenchmark: (payload: { benchmark_type: string; confidence_threshold?: number; video_id?: string }) =>
    request<BenchmarkRun>('/api/benchmarks', { method: 'POST', body: JSON.stringify(payload) }),
  downloadReport: async (analysisId: string, format: 'pdf' | 'csv' | 'json'): Promise<void> => {
    const headers = new Headers();
    const token = getAuthToken();
    if (token) {
      headers.set('Authorization', `Bearer ${token}`);
    }
    const res = await fetch(apiUrl(`/api/reports/${analysisId}?format=${format}`), { headers });
    if (!res.ok) {
      let msg = `Download failed (${res.status})`;
      try {
        const err = await res.json();
        if (err?.detail) msg = String(err.detail);
      } catch {
        // ignore
      }
      throw new Error(msg);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `nearguard_${analysisId.slice(0, 10)}.${format}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};
