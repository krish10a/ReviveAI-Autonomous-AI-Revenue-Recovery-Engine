"use client";

import React, { useEffect, useState } from "react";
import { useReducedMotion } from "motion/react";

/**
 * Isolated hero backdrop:
 * - Always renders a zero-cost GPU CSS aurora mesh immediately.
 * - Upgrades to WebGPU <Shader> (shaders/react) ONLY when `navigator.gpu` exists
 *   and `prefers-reduced-motion` is not enabled, keeping resource usage low.
 */
export function ShaderMeshBackdrop({ className = "" }: { className?: string }) {
  const prefersReduced = useReducedMotion();
  const [ShaderLayers, setShaderLayers] = useState<React.ComponentType | null>(null);

  useEffect(() => {
    if (prefersReduced) return;
    if (typeof navigator === "undefined" || !("gpu" in navigator)) return;

    let cancelled = false;
    (async () => {
      try {
        const gpu = (navigator as Navigator & { gpu?: { requestAdapter: () => Promise<unknown> } }).gpu;
        const adapter = gpu ? await gpu.requestAdapter() : null;
        if (!adapter || cancelled) return;
        const mod = await import("shaders/react");
        if (cancelled) return;
        const { Shader, MeshGradient, SimplexNoise } = mod;
        const WebGpuLayer = () => (
          <Shader className="absolute inset-0 h-full w-full pointer-events-none opacity-65">
            <MeshGradient
              colorA="#eef0ff"
              colorB="#cfe8fc"
              colorSpace="oklab"
              speed={0.28}
            />
            <SimplexNoise scale={2.4} speed={0.2} opacity={0.07} blendMode="softLight" />
          </Shader>
        );
        setShaderLayers(() => WebGpuLayer);
      } catch {
        // Fallback silently to CSS aurora mesh
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [prefersReduced]);

  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none absolute inset-0 overflow-hidden aurora-fallback ${className}`}
    >
      <div className="aurora-orb absolute -left-24 -top-20 h-64 w-64 rounded-full bg-[#5145FF]/14 blur-3xl" />
      <div className="aurora-orb absolute -right-16 -bottom-24 h-72 w-72 rounded-full bg-[#06B6D4]/14 blur-3xl" />
      {ShaderLayers ? <ShaderLayers /> : null}
    </div>
  );
}
