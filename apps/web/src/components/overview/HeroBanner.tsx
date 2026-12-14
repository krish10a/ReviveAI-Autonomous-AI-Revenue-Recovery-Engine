"use client";

import React from "react";
import { motion } from "motion/react";
import { Cpu, Database, Play, RefreshCw, ShieldCheck, Sparkles } from "lucide-react";
import { ShaderMeshBackdrop } from "@/components/motion/ShaderMeshBackdrop";
import { StatusBadge } from "@/components/ui/StatusBadge";
import type { SystemHealthResponse } from "@/lib/api/types";

interface HeroBannerProps {
  health: SystemHealthResponse | null;
  loading: boolean;
  simulating: boolean;
  onRunSimulation: () => void;
  onRefresh: () => void;
}

export function HeroBanner({
  health,
  loading,
  simulating,
  onRunSimulation,
  onRefresh,
}: HeroBannerProps) {
  return (
    <section className="relative overflow-hidden rounded-2xl border border-[#D2D7F0] bg-white p-6 shadow-sm sm:p-7">
      <ShaderMeshBackdrop variant="hero" />
      <div className="relative z-10 flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
        <div className="max-w-2xl space-y-2.5">
          <div className="inline-flex items-center gap-2 rounded-full border border-[#5145FF]/25 bg-white/80 px-3 py-1 text-xs font-semibold text-[#5145FF] backdrop-blur-xs">
            <Sparkles className="h-3.5 w-3.5" />
            AI Suggests · Safety Rules Check · System Executes · Ledger Verifies
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-[#171A2B] sm:text-3xl">
            Payment Recovery Overview
          </h1>
          <p className="text-sm leading-relaxed text-[#4E5573]">
            Track failed payments, AI recovery predictions, 8 safety rules, and confirmed money recovered.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading || simulating}
            className="inline-flex items-center gap-2 rounded-xl border border-[#D2D7F0] bg-white/90 px-4 py-2.5 text-sm font-medium text-[#171A2B] shadow-xs transition hover:bg-[#EEF0FF] disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>

          <motion.button
            type="button"
            whileHover={{ scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
            onClick={onRunSimulation}
            disabled={simulating}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#5145FF] to-[#6366F1] px-5 py-2.5 text-sm font-semibold text-white shadow-md shadow-[#5145FF]/25 transition hover:brightness-105 disabled:opacity-60"
          >
            <Play className={`h-4 w-4 ${simulating ? "animate-pulse" : ""}`} />
            {simulating ? "Running Batch..." : "Run Demo Simulation"}
          </motion.button>
        </div>
      </div>

      {/* Live Subsystem Health Telemetry Strip */}
      <div className="relative z-10 mt-6 grid grid-cols-1 gap-2.5 border-t border-[#D2D7F0]/80 pt-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="flex items-center justify-between rounded-xl border border-[#D2D7F0]/80 bg-white/80 px-3.5 py-2 backdrop-blur-xs">
          <span className="flex items-center gap-2 text-xs font-medium text-[#4E5573]">
            <Database className="h-3.5 w-3.5 text-[#5145FF]" />
            Database
          </span>
          {health ? (
            <span className="font-mono text-xs font-semibold text-[#171A2B]">
              {health.database.engine} · {health.database.latency_ms}ms
            </span>
          ) : (
            <span className="font-mono text-xs text-[#767E9D]">—</span>
          )}
        </div>

        <div className="flex items-center justify-between rounded-xl border border-[#D2D7F0]/80 bg-white/80 px-3.5 py-2 backdrop-blur-xs">
          <span className="flex items-center gap-2 text-xs font-medium text-[#4E5573]">
            <Cpu className="h-3.5 w-3.5 text-[#06B6D4]" />
            ML Predictor
          </span>
          {health ? (
            <StatusBadge
              value={health.ml.is_trained ? "trained_ml" : "fallback_heuristic"}
              label={health.ml.is_trained ? `Trained ${health.ml.version ?? ""}` : "Heuristic"}
            />
          ) : (
            <span className="font-mono text-xs text-[#767E9D]">—</span>
          )}
        </div>

        <div className="flex items-center justify-between rounded-xl border border-[#D2D7F0]/80 bg-white/80 px-3.5 py-2 backdrop-blur-xs">
          <span className="flex items-center gap-2 text-xs font-medium text-[#4E5573]">
            <ShieldCheck className="h-3.5 w-3.5 text-[#10B981]" />
            Policy Barrier
          </span>
          {health ? (
            <span className="font-mono text-xs font-semibold text-[#047857]">
              {health.policy_engine.rules_active} Rules Active
            </span>
          ) : (
            <span className="font-mono text-xs text-[#767E9D]">—</span>
          )}
        </div>

        <div className="flex items-center justify-between rounded-xl border border-[#D2D7F0]/80 bg-white/80 px-3.5 py-2 backdrop-blur-xs">
          <span className="text-xs font-medium text-[#4E5573]">Executor / Verify</span>
          {health ? (
            <span className="font-mono text-xs font-semibold text-[#171A2B]">
              {health.executor.execution_mode} · event-proof
            </span>
          ) : (
            <span className="font-mono text-xs text-[#767E9D]">—</span>
          )}
        </div>
      </div>
    </section>
  );
}
