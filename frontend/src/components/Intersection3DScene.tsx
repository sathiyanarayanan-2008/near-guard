import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { Line, OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import { EyeOff, Sparkles } from 'lucide-react';

function supportsWebGL(): boolean {
  try {
    if (typeof document === 'undefined' || typeof navigator !== 'undefined' && /jsdom/i.test(navigator.userAgent)) {
      return false;
    }
    const canvas = document.createElement('canvas');
    return !!(
      window.WebGLRenderingContext &&
      (canvas.getContext('webgl2') || canvas.getContext('webgl') || canvas.getContext('experimental-webgl'))
    );
  } catch {
    return false;
  }
}

class WebGLErrorBoundary extends React.Component<
  { fallback: React.ReactNode; children: React.ReactNode },
  { hasError: boolean }
> {
  constructor(props: { fallback: React.ReactNode; children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  render() {
    if (this.state.hasError) return this.props.fallback;
    return this.props.children;
  }
}

function MovingAgent({
  start,
  end,
  speed,
  color,
  size,
  reducedMotion,
}: {
  start: [number, number, number];
  end: [number, number, number];
  speed: number;
  color: string;
  size: [number, number, number];
  reducedMotion: boolean;
}) {
  const ref = useRef<THREE.Mesh>(null);
  useFrame(({ clock }) => {
    if (!ref.current) return;
    const t = reducedMotion ? 0.42 : (clock.getElapsedTime() * speed) % 1;
    ref.current.position.set(
      THREE.MathUtils.lerp(start[0], end[0], t),
      THREE.MathUtils.lerp(start[1], end[1], t),
      THREE.MathUtils.lerp(start[2], end[2], t)
    );
  });
  return (
    <mesh ref={ref} position={start}>
      <boxGeometry args={size} />
      <meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.25} />
    </mesh>
  );
}

function IntersectionWorld({ reducedMotion }: { reducedMotion: boolean }) {
  const zebraStripes = useMemo(() => [-2.1, -1.25, -0.4, 0.45, 1.3, 2.15], []);
  return (
    <>
      <ambientLight intensity={0.75} />
      <directionalLight position={[10, 14, 8]} intensity={1.1} />

      {/* Ground */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]}>
        <planeGeometry args={[28, 28]} />
        <meshStandardMaterial color="#091326" />
      </mesh>

      {/* Roads */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]}>
        <planeGeometry args={[26, 6]} />
        <meshStandardMaterial color="#18253f" />
      </mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.002, 0]}>
        <planeGeometry args={[6, 26]} />
        <meshStandardMaterial color="#18253f" />
      </mesh>

      {/* Pedestrian Crosswalk */}
      {zebraStripes.map((x, idx) => (
        <mesh key={idx} rotation={[-Math.PI / 2, 0, 0]} position={[x, 0.01, 3.6]}>
          <planeGeometry args={[0.45, 1.6]} />
          <meshStandardMaterial color="#e2e8f0" />
        </mesh>
      ))}

      {/* Illustrative Conflict Zone Highlight */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0.4, 0.015, 3.5]}>
        <ringGeometry args={[1.1, 1.45, 32]} />
        <meshBasicMaterial color="#ef4444" transparent opacity={0.65} />
      </mesh>

      {/* Illustrative Trajectory Lines */}
      <Line
        points={[[-10, 0.08, 1.3], [10, 0.08, 1.3]]}
        color="#22d3ee"
        lineWidth={2}
        dashed
        dashSize={0.5}
        gapSize={0.3}
      />
      <Line
        points={[[0.9, 0.08, -10], [0.9, 0.08, 10]]}
        color="#f59e0b"
        lineWidth={2}
        dashed
        dashSize={0.45}
        gapSize={0.25}
      />
      <Line
        points={[[-3.5, 0.08, 3.6], [3.5, 0.08, 3.6]]}
        color="#14b8a6"
        lineWidth={2}
      />

      {/* Vehicles, Motorcycles, and Pedestrians */}
      <MovingAgent start={[-10, 0.35, -1.2]} end={[10, 0.35, -1.2]} speed={0.14} color="#38bdf8" size={[1.8, 0.65, 0.95]} reducedMotion={reducedMotion} />
      <MovingAgent start={[1.0, 0.3, -10]} end={[1.0, 0.3, 10]} speed={0.19} color="#f59e0b" size={[0.55, 0.55, 1.15]} reducedMotion={reducedMotion} />
      <MovingAgent start={[-3.2, 0.4, 3.6]} end={[3.2, 0.4, 3.6]} speed={0.11} color="#14b8a6" size={[0.35, 0.8, 0.35]} reducedMotion={reducedMotion} />

      <OrbitControls enableZoom={false} enablePan={false} maxPolarAngle={Math.PI / 2.25} />
    </>
  );
}

export const Intersection3DScene: React.FC = () => {
  const [webglOk, setWebglOk] = useState<boolean>(() => supportsWebGL());
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    setWebglOk(supportsWebGL());
    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    if (mq?.matches) setReducedMotion(true);
  }, []);

  const staticFallback = (
    <div className="h-64 w-full bg-[#081226] flex flex-col items-center justify-center p-6 text-center">
      <svg viewBox="0 0 320 140" className="w-72 h-32 mb-2" aria-label="Static intersection fallback">
        <rect x="0" y="50" width="320" height="40" fill="#18253f" />
        <rect x="140" y="0" width="40" height="140" fill="#18253f" />
        <circle cx="160" cy="96" r="14" fill="none" stroke="#ef4444" strokeWidth="2.5" strokeDasharray="3 3" />
        <rect x="85" y="58" width="22" height="10" rx="2" fill="#38bdf8" />
        <rect x="156" y="106" width="8" height="14" rx="2" fill="#f59e0b" />
        <circle cx="148" cy="95" r="4" fill="#14b8a6" />
      </svg>
      <p className="text-xs text-slate-400">
        Static 2D intersection diagram shown (WebGL unavailable on this device).
      </p>
    </div>
  );

  return (
    <div className="glass-panel rounded-2xl overflow-hidden relative">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-b border-cyan-500/20 bg-navy-950/70">
        <div className="flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-cyan-400" />
          <span className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
            Conceptual Illustration Only — Not Live Road Intelligence
          </span>
        </div>
        <button
          type="button"
          onClick={() => setReducedMotion((v) => !v)}
          className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-lg bg-slate-800/80 hover:bg-slate-700 text-slate-200 border border-slate-700"
        >
          <EyeOff className="w-3.5 h-3.5" />
          {reducedMotion ? 'Motion: Reduced' : 'Reduce Motion'}
        </button>
      </div>

      {webglOk ? (
        <WebGLErrorBoundary fallback={staticFallback}>
          <div className="h-64 w-full bg-[#060d1b]">
            <Canvas camera={{ position: [9, 8.5, 11], fov: 42 }}>
              <IntersectionWorld reducedMotion={reducedMotion} />
            </Canvas>
          </div>
        </WebGLErrorBoundary>
      ) : (
        staticFallback
      )}

      <div className="px-4 py-2.5 bg-navy-950/80 border-t border-cyan-500/10 flex flex-wrap gap-4 text-xs text-slate-300">
        <span className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-sm bg-sky-400" /> Vehicle</span>
        <span className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-sm bg-amber-500" /> Motorcycle</span>
        <span className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-teal-400" /> Pedestrian</span>
        <span className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full border border-red-500" /> Illustrative Conflict Zone</span>
      </div>
    </div>
  );
};
