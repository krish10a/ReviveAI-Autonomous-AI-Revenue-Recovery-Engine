"use client";

import React, { useEffect, useState } from "react";
import { useReducedMotion } from "motion/react";

type BackdropVariant = "page" | "hero";

/**
 * Isolated GPU-friendly backdrop with two distinct harmonious light-mode variants:
 * - "page": soft atmospheric lavender-indigo/ice-blue canvas behind all 5 pages
 * - "hero": richer electric-indigo / cyan / violet featured aurora for HeroBanner
 */
export function ShaderMeshBackdrop({
  variant = "page",
  className = "",
}: {
  variant?: BackdropVariant;
  className?: string;
}) {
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

        const isHero = variant === "hero";
        const WebGpuLayer = () => (
          <Shader className="absolute inset-0 h-full w-full pointer-events-none opacity-80">
            <MeshGradient
              colorA={isHero ? "#dde2ff" : "#eef0ff"}
              colorB={isHero ? "#bae6fd" : "#e0f2fe"}
              colorSpace="oklab"
              speed={isHero ? 0.34 : 0.18}
            />
            <SimplexNoise
              scale={isHero ? 2.6 : 1.8}
              speed={isHero ? 0.24 : 0.12}
              opacity={isHero ? 0.08 : 0.04}
              blendMode="softLight"
            />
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
  }, [prefersReduced, variant]);

  if (variant === "hero") {
    return (
      <div
        aria-hidden="true"
        className={`pointer-events-none absolute inset-0 overflow-hidden ${className}`}
        style={{
          background:
            "radial-gradient(65% 110% at 10% 15%, rgba(81, 69, 255, 0.22), transparent 65%), radial-gradient(60% 100% at 92% 20%, rgba(6, 182, 212, 0.22), transparent 65%), radial-gradient(50% 90% at 55% 100%, rgba(139, 92, 246, 0.16), transparent 65%), linear-gradient(135deg, #eef0ff 0%, #e6f4fe 55%, #f3e8ff 100%)",
        }}
      >
        <div className="aurora-orb absolute -left-20 -top-20 h-64 w-64 rounded-full bg-[#5145FF]/20 blur-3xl" />
        <div className="aurora-orb absolute -right-16 -bottom-24 h-72 w-72 rounded-full bg-[#06B6D4]/22 blur-3xl" />
        {ShaderLayers ? <ShaderLayers /> : null}
      </div>
    );
  }

  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none overflow-hidden ${className}`}
      style={{
        background:
          "radial-gradient(55% 60% at 12% 10%, rgba(81, 69, 255, 0.11), transparent 70%), radial-gradient(50% 55% at 88% 18%, rgba(6, 182, 212, 0.10), transparent 70%), radial-gradient(60% 60% at 50% 92%, rgba(139, 92, 246, 0.09), transparent 70%), linear-gradient(180deg, #f5f7ff 0%, #eef2ff 50%, #f0f9ff 100%)",
      }}
    >
      <div className="aurora-orb absolute left-[8%] top-[12%] h-96 w-96 rounded-full bg-[#5145FF]/10 blur-3xl" />
      <div className="aurora-orb absolute right-[10%] bottom-[10%] h-96 w-96 rounded-full bg-[#06B6D4]/10 blur-3xl" />
      {ShaderLayers ? <ShaderLayers /> : null}
    </div>
  );
}
