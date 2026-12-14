"use client";

import React, { useState } from "react";
import { motion } from "motion/react";
import { FlaskConical, Play, RotateCcw, TrendingUp } from "lucide-react";
import { useExperiment } from "@/hooks/useExperiment";
import { PageTransition } from "@/components/motion/PageTransition";
import { AnimatedNumber } from "@/components/motion/AnimatedNumber";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { formatINR, formatPercent } from "@/lib/format";

export default function ExperimentsPage() {
  const [casesPerGroup, setCasesPerGroup] = useState(50);
  const [seed, setSeed] = useState(42);
  const { result, loading, error, run, reset } = useExperiment();

  const handleRun = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await run({ cases_per_group: casesPerGroup, seed });
    } catch {
      // handled by hook error state
    }
  };

  return (
    <PageTransition className="space-y-6">
      <div className="rounded-2xl border border-[#F59E0B]/40 bg-[#FFFBEB] px-4 py-3 text-xs font-semibold text-[#92400E]">
        SYNTHETIC CONTROLLED SIMULATION — NOT LIVE BUSINESS RESULTS. Paired replay evaluates the exact same deterministic synthetic cohort under Static Retry vs ReviveAI.
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[#171A2B]">Controlled Experiments</h1>
          <p className="mt-1 text-sm text-[#4E5573]">
            Reproducible Control vs ReviveAI counterfactual simulation with fixed random seed.
          </p>
        </div>

        <form onSubmit={handleRun} className="flex flex-wrap items-center gap-2.5">
          <label className="flex items-center gap-2 rounded-xl border border-[#D2D7F0] bg-white px-3 py-1.5 text-xs font-semibold text-[#4E5573]">
            Cohort Size
            <select
              value={casesPerGroup}
              onChange={(e) => setCasesPerGroup(Number(e.target.value))}
              className="bg-transparent font-mono text-[#171A2B] outline-none"
            >
              <option value={25}>25</option>
              <option value={50}>50</option>
              <option value={100}>100</option>
              <option value={200}>200</option>
            </select>
          </label>

          <label className="flex items-center gap-2 rounded-xl border border-[#D2D7F0] bg-white px-3 py-1.5 text-xs font-semibold text-[#4E5573]">
            Seed
            <input
              type="number"
              value={seed}
              onChange={(e) => setSeed(Number(e.target.value))}
              className="w-16 bg-transparent font-mono text-[#171A2B] outline-none"
            />
          </label>

          {result ? (
            <button
              type="button"
              onClick={reset}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#D2D7F0] bg-white px-3.5 py-2 text-xs font-semibold text-[#4E5573] transition hover:bg-[#EEF0FF]"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset
            </button>
          ) : null}

          <motion.button
            type="submit"
            whileHover={{ scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-xl bg-[#5145FF] px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-[#4236EB] disabled:opacity-60"
          >
            <Play className="h-3.5 w-3.5" />
            {loading ? "Running..." : "Run Experiment"}
          </motion.button>
        </form>
      </div>

      {error ? <ErrorState message={error} /> : null}

      {!result && !loading ? (
        <EmptyState
          icon={FlaskConical}
          title="No Synthetic Experiment Executed Yet"
          description="Select a cohort size and deterministic seed above, then click Run Experiment to evaluate Control vs ReviveAI on the identical synthetic population."
          action={
            <button
              type="button"
              onClick={() => run({ cases_per_group: casesPerGroup, seed })}
              className="rounded-xl bg-[#5145FF] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#4236EB]"
            >
              Run Experiment (n={casesPerGroup}, seed={seed})
            </button>
          }
        />
      ) : null}

      {result ? (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-6"
        >
          {/* Lift Summary Banner */}
          <div className="stitch-card bg-gradient-to-r from-[#EEF0FF] via-white to-[#ECFEFF] p-6">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
              <div className="space-y-1">
                <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#5145FF]">
                  <TrendingUp className="h-4 w-4" />
                  Synthetic Simulation Lift Summary (Seed {result.metadata.seed} · n={result.metadata.sample_size})
                </div>
                <p className="text-3xl font-bold text-[#171A2B]">
                  +<AnimatedNumber value={result.impact_metrics.recovery_lift_percentage_points} formatter={(v) => formatPercent(v, 1)} />{" "}
                  <span className="text-base font-medium text-[#4E5573]">
                    absolute points ({formatPercent(result.impact_metrics.relative_lift_percent, 1)} relative)
                  </span>
                </p>
              </div>

              <div className="grid grid-cols-2 gap-4 sm:gap-6">
                <div>
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-[#767E9D]">
                    Gross Incremental
                  </span>
                  <p className="font-mono text-lg font-bold text-[#171A2B]">
                    {formatINR(result.impact_metrics.incremental_revenue_recovered)}
                  </p>
                </div>
                <div>
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-[#767E9D]">
                    Net Incremental
                  </span>
                  <p className="font-mono text-lg font-bold text-[#047857]">
                    {formatINR(result.impact_metrics.net_incremental_revenue)}
                  </p>
                </div>
              </div>
            </div>
          </div>

          {/* Side-by-Side Comparison */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {[
              { title: "Control Group", badge: "Static Retry", data: result.control_group, barColor: "bg-[#9CA3AF]" },
              { title: "ReviveAI Treatment", badge: result.metadata.ml_model_trained ? "Trained ML + Policy" : "Heuristic + Policy", data: result.ai_group, barColor: "bg-gradient-to-r from-[#5145FF] to-[#10B981]" },
            ].map((arm) => (
              <div key={arm.title} className="stitch-card p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-base font-bold text-[#171A2B]">{arm.title}</h2>
                    <p className="text-xs text-[#4E5573]">{arm.data.strategy}</p>
                  </div>
                  <span className="rounded-full bg-[#EEF0FF] px-3 py-1 font-mono text-xs font-semibold text-[#5145FF]">
                    {arm.badge}
                  </span>
                </div>

                <div>
                  <div className="flex justify-between text-xs font-semibold">
                    <span>Recovery Rate ({arm.data.recovered_cases}/{result.metadata.sample_size})</span>
                    <span className="font-mono">{formatPercent(arm.data.recovery_rate_percent, 2)}</span>
                  </div>
                  <div className="mt-1.5 h-3 w-full overflow-hidden rounded-full bg-[#EEF0FF]">
                    <motion.div
                      initial={{ width: 0 }}
                      animate={{ width: `${Math.min(100, arm.data.recovery_rate_percent)}%` }}
                      transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
                      className={`h-full rounded-full ${arm.barColor}`}
                    />
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-3 border-t border-[#E4E8FF] pt-4 text-xs">
                  <div>
                    <span className="text-[#767E9D]">Gross Recovered</span>
                    <p className="mt-0.5 font-mono font-bold text-[#171A2B]">
                      {formatINR(arm.data.recovered_revenue)}
                    </p>
                  </div>
                  <div>
                    <span className="text-[#767E9D]">Action Cost</span>
                    <p className="mt-0.5 font-mono font-bold text-[#171A2B]">
                      {formatINR(arm.data.action_cost)}
                    </p>
                  </div>
                  <div>
                    <span className="text-[#767E9D]">Net Value</span>
                    <p className="mt-0.5 font-mono font-bold text-[#047857]">
                      {formatINR(arm.data.net_recovered_revenue)}
                    </p>
                  </div>
                </div>
              </div>
            ))}
          </div>

          <details className="stitch-card p-5 text-xs text-[#4E5573]">
            <summary className="cursor-pointer font-semibold text-[#171A2B]">
              Simulation Methodology &amp; Caveats
            </summary>
            <p className="mt-2 leading-relaxed">
              {result.metadata.methodology}. Outcomes are sampled from synthetic conditional ground-truth probabilities with fixed seed {result.metadata.seed}. These figures validate comparative pipeline behavior only and do not represent live merchant causal lift.
            </p>
          </details>
        </motion.div>
      ) : null}
    </PageTransition>
  );
}
