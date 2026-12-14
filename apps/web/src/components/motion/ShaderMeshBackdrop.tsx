"use client";

import React, { useEffect, useState } from "react";
import { motion, useReducedMotion } from "motion/react";

type BackdropVariant = "page" | "hero";

/**
 * Isolated GPU-friendly animated backdrop with two distinct harmonious light-mode variants:
 * - "page": visible atmospheric periwinkle-indigo / ice-cyan / soft-violet aurora behind all 5 pages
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
          <Shader className="absolute inset-0 h-full w-full pointer-events-none opacity-85">
            <MeshGradient
              colorA={isHero ? "#a5b4fc" : "#c7d2fe"}
              colorB={isHero ? "#67e8f9" : "#a5f3fc"}
              colorSpace="oklab"
              speed={isHero ? 0.45 : 0.3}
            />
            <SimplexNoise
              scale={isHero ? 2.6 : 2.0}
              speed={isHero ? 0.28 : 0.18}
              opacity={isHero ? 0.09 : 0.06}
              blendMode="softLight"
            />
          </Shader>
        );
        setShaderLayers(() => WebGpuLayer);
      } catch {
        // Fallback silently to CSS/Motion aurora mesh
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
            "radial-gradient(65% 110% at 10% 15%, rgba(79, 70, 229, 0.28), transparent 65%), radial-gradient(60% 100% at 92% 20%, rgba(6, 182, 212, 0.28), transparent 65%), radial-gradient(50% 90% at 55% 100%, rgba(139, 92, 246, 0.22), transparent 65%), linear-gradient(135deg, #eef0ff 0%, #cfeafe 55%, #e9d5ff 100%)",
        }}
      >
        <motion.div
          animate={
            prefersReduced
              ? undefined
              : { x: [0, 28, -14, 0], y: [0, -18, 14, 0], scale: [1, 1.1, 0.95, 1] }
          }
          transition={{ duration: 12, repeat: Infinity, ease: "easeInOut" }}
          className="absolute -left-16 -top-16 h-72 w-72 rounded-full bg-[#4F46E5]/30 blur-3xl will-change-transform"
        />
        <motion.div
          animate={
            prefersReduced
              ? undefined
              : { x: [0, -26, 16, 0], y: [0, 20, -12, 0], scale: [1, 0.94, 1.1, 1] }
          }
          transition={{ duration: 14, repeat: Infinity, ease: "easeInOut" }}
          className="absolute -right-14 -bottom-20 h-80 w-80 rounded-full bg-[#06B6D4]/30 blur-3xl will-change-transform"
        />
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
          "linear-gradient(155deg, #dbe4ff 0%, #dff3ff 52%, #eae6ff 100%)",
      }}
    >
      {/* Subtle architectural dot-grid */}
      <div
        className="absolute inset-0 opacity-35"
        style={{
          backgroundImage: "radial-gradient(#818cf8 1px, transparent 1px)",
          backgroundSize: "24px 24px",
        }}
      />
      <motion.div
        animate={
          prefersReduced
            ? undefined
            : { x: [0, 56, -28, 0], y: [0, 34, -22, 0], scale: [1, 1.14, 0.92, 1] }
        }
        transition={{ duration: 14, repeat: Infinity, ease: "easeInOut" }}
        className="absolute -left-20 top-[4%] h-[30rem] w-[30rem] rounded-full bg-[#5145FF]/28 blur-3xl will-change-transform"
      />
      <motion.div
        animate={
          prefersReduced
            ? undefined
            : { x: [0, -48, 28, 0], y: [0, -32, 24, 0], scale: [1, 0.92, 1.12, 1] }
        }
        transition={{ duration: 18, repeat: Infinity, ease: "easeInOut" }}
        className="absolute -right-20 top-[14%] h-[28rem] w-[28rem] rounded-full bg-[#06B6D4]/26 blur-3xl will-change-transform"
      />
      <motion.div
        animate={
          prefersReduced
            ? undefined
            : { x: [0, 36, -36, 0], y: [0, -26, 20, 0], scale: [1, 1.1, 0.94, 1] }
        }
        transition={{ duration: 16, repeat: Infinity, ease: "easeInOut" }}
        className="absolute left-[28%] bottom-[-8%] h-[26rem] w-[26rem] rounded-full bg-[#8B5CF6]/24 blur-3xl will-change-transform"
      />
      {ShaderLayers ? <ShaderLayers /> : null}
    </div>
  );
}
