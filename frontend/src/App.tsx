import React, { useCallback, useEffect, useState } from 'react';
import { SidebarLayout } from './components/SidebarLayout';
import { BenchmarksPage } from './pages/BenchmarksPage';
import { DigitalTwinPage } from './pages/DigitalTwinPage';
import { EvidenceReportsPage } from './pages/EvidenceReportsPage';
import { NearMissPage } from './pages/NearMissPage';
import { ObjectTrackingPage } from './pages/ObjectTrackingPage';
import { OverviewPage } from './pages/OverviewPage';
import { RiskIntelligencePage } from './pages/RiskIntelligencePage';
import { RoadVisionPage } from './pages/RoadVisionPage';
import { SafetyHotspotsPage } from './pages/SafetyHotspotsPage';
import { SettingsAboutPage } from './pages/SettingsAboutPage';
import { api } from './services/api';
import type {
  AnalysisJob,
  DashboardSummary,
  HealthResponse,
  NearMissEvent,
  RiskThresholdsConfig,
  SystemDependenciesResponse,
  VideoUpload,
} from './types/api';

const DEFAULT_THRESHOLDS: RiskThresholdsConfig = {
  ttc_high_sec: 1.5,
  ttc_moderate_sec: 3.0,
  pet_high_sec: 1.0,
  pet_moderate_sec: 2.5,
  prediction_horizon_sec: 4.0,
  collision_distance_m: 2.0,
  uncalibrated_distance_px: 85.0,
  min_track_quality: 0.35,
};

export const App: React.FC = () => {
  const [activePage, setActivePage] = useState('overview');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [deps, setDeps] = useState<SystemDependenciesResponse | null>(null);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const [videos, setVideos] = useState<VideoUpload[]>([]);
  const [analyses, setAnalyses] = useState<AnalysisJob[]>([]);
  const [events, setEvents] = useState<NearMissEvent[]>([]);
  const [selectedVideoId, setSelectedVideoId] = useState<string | null>(null);
  const [thresholds, setThresholds] = useState<RiskThresholdsConfig>(DEFAULT_THRESHOLDS);

  const refreshAll = useCallback(async () => {
    try {
      const h = await api.health();
      setHealth(h);
      setHealthError(null);
    } catch (err) {
      setHealthError(err instanceof Error ? err.message : 'Offline');
    }

    try {
      const [sum, vids, ans, evs] = await Promise.all([
        api.dashboardSummary(),
        api.listVideos(),
        api.listAnalyses(),
        api.listEvents(),
      ]);
      setSummary(sum);
      setSummaryError(null);
      setVideos(vids);
      setAnalyses(ans);
      setEvents(evs);
      setSelectedVideoId((prev) => prev ?? vids[0]?.id ?? null);
    } catch (err) {
      setSummaryError(err instanceof Error ? err.message : 'Backend API unavailable.');
    }
  }, []);

  const refreshDeps = useCallback(async () => {
    try {
      setDeps(await api.dependencies());
    } catch {
      // ignore if backend offline
    }
  }, []);

  useEffect(() => {
    refreshAll();
    refreshDeps();
  }, [refreshAll, refreshDeps]);

  return (
    <SidebarLayout activePage={activePage} onNavigate={setActivePage} health={health} healthError={healthError}>
      {activePage === 'overview' && (
        <OverviewPage
          summary={summary}
          latestAnalysis={analyses.find((a) => a.status === 'completed') ?? null}
          onNavigate={setActivePage}
          error={summaryError}
        />
      )}
      {activePage === 'road-vision' && (
        <RoadVisionPage
          videos={videos}
          analyses={analyses}
          selectedVideoId={selectedVideoId}
          onSelectVideo={setSelectedVideoId}
          onRefresh={refreshAll}
          defaultThresholds={thresholds}
        />
      )}
      {activePage === 'object-tracking' && (
        <ObjectTrackingPage
          videos={videos}
          analyses={analyses}
          selectedVideoId={selectedVideoId}
          onSelectVideo={setSelectedVideoId}
        />
      )}
      {activePage === 'near-miss' && (
        <NearMissPage
          events={events}
          thresholds={thresholds}
          onChangeThresholds={setThresholds}
          onRefresh={refreshAll}
        />
      )}
      {activePage === 'risk-intelligence' && (
        <RiskIntelligencePage analyses={analyses} events={events} />
      )}
      {activePage === 'hotspots' && <SafetyHotspotsPage videos={videos} />}
      {activePage === 'digital-twin' && <DigitalTwinPage deps={deps} />}
      {activePage === 'evidence' && (
        <EvidenceReportsPage analyses={analyses} events={events} onRefresh={refreshAll} />
      )}
      {activePage === 'benchmarks' && <BenchmarksPage />}
      {activePage === 'settings' && (
        <SettingsAboutPage health={health} deps={deps} onRefreshDeps={refreshDeps} />
      )}
    </SidebarLayout>
  );
};

export default App;
