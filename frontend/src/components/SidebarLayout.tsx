import React, { useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Archive,
  BarChart3,
  Cpu,
  Crosshair,
  Eye,
  LayoutDashboard,
  MapPin,
  Menu,
  Settings,
  ShieldAlert,
  X,
} from 'lucide-react';
import type { HealthResponse } from '../types/api';

export interface NavItem {
  id: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}

export const NAV_ITEMS: NavItem[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'road-vision', label: 'Road Vision', icon: Eye },
  { id: 'object-tracking', label: 'Object Tracking', icon: Crosshair },
  { id: 'near-miss', label: 'Near-Miss Analyzer', icon: AlertTriangle },
  { id: 'risk-intelligence', label: 'Risk Intelligence', icon: ShieldAlert },
  { id: 'hotspots', label: 'Safety Hotspots', icon: MapPin },
  { id: 'digital-twin', label: 'Safety Digital Twin', icon: Cpu },
  { id: 'evidence', label: 'Evidence & Reports', icon: Archive },
  { id: 'benchmarks', label: 'Benchmarks', icon: BarChart3 },
  { id: 'settings', label: 'Settings & About', icon: Settings },
];

interface SidebarLayoutProps {
  activePage: string;
  onNavigate: (id: string) => void;
  health: HealthResponse | null;
  healthError: string | null;
  children: React.ReactNode;
}

export const SidebarLayout: React.FC<SidebarLayoutProps> = ({
  activePage,
  onNavigate,
  health,
  healthError,
  children,
}) => {
  const [mobileOpen, setMobileOpen] = useState(false);

  const navList = (
    <nav aria-label="Main Navigation" className="space-y-1 px-3 py-4">
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const active = activePage === item.id;
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => {
              onNavigate(item.id);
              setMobileOpen(false);
            }}
            className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-colors ${
              active
                ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-400/30'
                : 'text-slate-300 hover:bg-slate-800/70 hover:text-white border border-transparent'
            }`}
          >
            <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-cyan-400' : 'text-slate-400'}`} />
            <span className="truncate">{item.label}</span>
          </button>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-screen flex bg-[#060d1b] text-slate-100">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:flex-col lg:w-64 lg:shrink-0 border-r border-slate-800/90 bg-[#081124]">
        <div className="px-5 py-5 border-b border-slate-800/90">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-400 to-teal-500 flex items-center justify-center text-slate-950 font-bold">
              NG
            </div>
            <div>
              <div className="font-bold tracking-tight text-white">NearGuard AI</div>
              <div className="text-[11px] text-cyan-300/90">IIT Madras Hackathon 2027</div>
            </div>
          </div>
          <p className="mt-2.5 text-[11px] text-slate-400 leading-snug">
            Detect the danger before it becomes a disaster.
          </p>
        </div>

        <div className="flex-1 overflow-y-auto">{navList}</div>

        <div className="p-4 border-t border-slate-800/90 text-xs space-y-1.5">
          <div className="flex items-center gap-2">
            <Activity className={`w-3.5 h-3.5 ${health?.database_connected ? 'text-emerald-400' : 'text-red-400'}`} />
            <span className="text-slate-300">
              Backend: {health ? (health.status === 'ok' ? 'Connected' : health.status) : healthError ? 'Offline' : 'Checking...'}
            </span>
          </div>
          {health?.local_demo_mode && (
            <div className="inline-block px-2 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30 text-[11px]">
              Local Demo Mode
            </div>
          )}
          <div className="text-[11px] text-slate-500">Team Hackers • Easwari Engg. College</div>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
          <aside className="relative w-72 max-w-full bg-[#081124] border-r border-slate-800 flex flex-col z-10">
            <div className="flex items-center justify-between px-4 py-4 border-b border-slate-800">
              <span className="font-bold text-white">NearGuard AI</span>
              <button type="button" onClick={() => setMobileOpen(false)} className="p-1 text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto">{navList}</div>
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 flex items-center justify-between gap-3 px-4 sm:px-6 py-3 border-b border-slate-800/90 bg-[#060d1b]/90 backdrop-blur-md">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg bg-slate-800/70 text-slate-200"
              aria-label="Open navigation"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div>
              <h1 className="text-base sm:text-lg font-semibold text-white">
                {NAV_ITEMS.find((n) => n.id === activePage)?.label ?? 'NearGuard AI'}
              </h1>
              <p className="text-xs text-slate-400 hidden sm:block">
                Advisory Road Safety Research Prototype — Protecting Two-Wheeler Riders &amp; Pedestrians
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 text-xs">
            <span className="px-2.5 py-1 rounded-full bg-cyan-500/10 text-cyan-300 border border-cyan-500/25">
              Research Prototype
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto space-y-6">{children}</main>
      </div>
    </div>
  );
};
