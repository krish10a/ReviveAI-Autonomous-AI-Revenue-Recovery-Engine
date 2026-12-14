"use client";

import React, { useEffect, useState } from "react";
import { motion, useReducedMotion } from "motion/react";

type BackdropVariant = "page" | "hero";

/**
 * Isolated GPU-friendly animated backdrop with two distinct harmonious light-mode variants:
 * - "page": motion-filled soft lavender-indigo / sky / mint-cyan aurora behind all 5 pages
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
              colorA={isHero ? "#dde2ff" : "#e8ecff"}
              colorB={isHero ? "#bae6fd" : "#d8f3ff"}
              colorSpace="oklab"
              speed={isHero ? 0.38 : 0.24}
            />
            <SimplexNoise
              scale={isHero ? 2.6 : 1.9}
              speed={isHero ? 0.26 : 0.16}
              opacity={isHero ? 0.08 : 0.05}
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
            "radial-gradient(65% 110% at 10% 15%, rgba(81, 69, 255, 0.24), transparent 65%), radial-gradient(60% 100% at 92% 20%, rgba(6, 182, 212, 0.24), transparent 65%), radial-gradient(50% 90% at 55% 100%, rgba(139, 92, 246, 0.18), transparent 65%), linear-gradient(135deg, #eef0ff 0%, #e6f4fe 55%, #f3e8ff 100%)",
        }}
      >
        <motion.div
          animate={
            prefersReduced
              ? undefined
              : { x: [0, 26, -12, 0], y: [0, -16, 12, 0], scale: [1, 1.08, 0.96, 1] }
          }
          transition={{ duration: 14, repeat: Infinity, ease: "easeInOut" }}
          className="absolute -left-20 -top-20 h-72 w-72 rounded-full bg-[#5145FF]/22 blur-3xl will-change-transform"
        />
        <motion.div
          animate={
            prefersReduced
              ? undefined
              : { x: [0, -24, 14, 0], y: [0, 18, -10, 0], scale: [1, 0.95, 1.08, 1] }
          }
          transition={{ duration: 16, repeat: Infinity, ease: "easeInOut" }}
          className="absolute -right-16 -bottom-24 h-80 w-80 rounded-full bg-[#06B6D4]/22 blur-3xl will-change-transform"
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
          "linear-gradient(180deg, #f3f5ff 0%, #ecf1ff 50%, #eef9ff 100%)",
      }}
    >
      <motion.div
        animate={
          prefersReduced
            ? undefined
            : { x: [0, 40, -20, 0], y: [0, 25, -18, 0], scale: [1, 1.1, 0.95, 1] }
        }
        transition={{ duration: 18, repeat: Infinity, ease: "easeInOut" }}
        className="absolute -left-24 top-[6%] h-[28rem] w-[28rem] rounded-full bg-[#5145FF]/14 blur-3xl will-change-transform"
      />
      <motion.div
        animate={
          prefersReduced
            ? undefined
            : { x: [0, -36, 22, 0], y: [0, -24, 18, 0], scale: [1, 0.94, 1.08, 1] }
        }
        transition={{ duration: 22, repeat: Infinity, ease: "easeInOut" }}
        className="absolute -right-20 top-[18%] h-[26rem] w-[26rem] rounded-full bg-[#06B6D4]/14 blur-3xl will-change-transform"
      />
      <motion.div
        animate={
          prefersReduced
            ? undefined
            : { x: [0, 28, -28, 0], y: [0, -20, 16, 0], scale: [1, 1.06, 0.96, 1] }
        }
        transition={{ duration: 20, repeat: Infinity, ease: "easeInOut" }}
        className="absolute left-[32%] bottom-[-10%] h-[24rem] w-[24rem] rounded-full bg-[#8B5CF6]/12 blur-3xl will-change-transform"
      />
      {ShaderLayers ? <ShaderLayers /> : null}
    </div>
  );
}
