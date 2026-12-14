"use client";

import React from "react";
import { Brain, Cpu } from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ProbabilityBar } from "@/components/ui/ProbabilityBar";
import { formatINR, formatLabel, formatPercent } from "@/lib/format";
import type { CaseDetailResponse } from "@/lib/api/types";

export function CaseDiagnosticsPanel({ detail }: { detail: CaseDetailResponse }) {
  const diag = detail.diagnosis;
  const preds = detail.predictions;
  const ms = detail.model_status;

  return (
    <div className="space-y-6">
      {/* AI Diagnosis Card */}
      <section className="stitch-card p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Brain className="h-5 w-5 text-[#5145FF]" />
            <h2 className="text-base font-bold text-[#171A2B]">Failure Diagnosis</h2>
          </div>
          {diag ? (
            <StatusBadge
              value={diag.source === "llm" ? "escalated" : "trained_ml"}
              label={diag.source === "llm" ? "LLM Diagnosis" : "Rule-Based Diagnosis"}
            />
          ) : null}
        </div>

        {diag ? (
          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-xl bg-[#F7F8FF] p-3.5">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#767E9D]">
                Root Category
              </p>
              <p className="mt-1 text-sm font-bold text-[#171A2B]">
                {formatLabel(diag.category)}
              </p>
            </div>
            <div className="rounded-xl bg-[#F7F8FF] p-3.5">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#767E9D]">
                Confidence
              </p>
              <p className="mt-1 font-mono text-sm font-bold text-[#5145FF]">
                {formatPercent(diag.confidence * 100, 0)}
              </p>
            </div>
            <div className="rounded-xl bg-[#F7F8FF] p-3.5">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#767E9D]">
                Customer Input Needed
              </p>
              <p className="mt-1 text-sm font-bold text-[#171A2B]">
                {diag.customer_action_required ? "Yes (Link / Auth)" : "No (Backend Retry)"}
              </p>
            </div>
          </div>
        ) : (
          <p className="mt-3 text-sm text-[#767E9D]">
            No diagnosis recorded yet. Click <strong>Run Evaluation</strong> to diagnose this case.
          </p>
        )}
      </section>

      {/* ML Action-Conditioned Predictions */}
      <section className="stitch-card p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Cpu className="h-5 w-5 text-[#06B6D4]" />
            <h2 className="text-base font-bold text-[#171A2B]">
              Action-Conditioned ML Predictions
            </h2>
          </div>
          <StatusBadge
            value={ms.source}
            label={
              ms.is_trained
                ? `Trained ML ${ms.version ?? ""}`
                : "Fallback Heuristic"
            }
          />
        </div>

        {preds.length === 0 ? (
          <p className="mt-3 text-sm text-[#767E9D]">
            No candidate action predictions persisted yet. Click <strong>Run Evaluation</strong> to score actions.
          </p>
        ) : (
          <div className="mt-4 space-y-5">
            <div className="space-y-3">
              {preds.map((p) => (
                <ProbabilityBar
                  key={p.id}
                  label={`${formatLabel(p.action_type)} · EV ${formatINR(p.expected_value)}`}
                  probability={p.probability}
                  eligible={p.eligible}
                />
              ))}
            </div>

            {/* Candidate Action Comparison Table */}
            <div className="overflow-x-auto rounded-xl border border-[#E4E8FF]">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F7F8FF] text-[11px] font-semibold uppercase tracking-wider text-[#767E9D]">
                  <tr>
                    <th className="px-3.5 py-2.5">Candidate Action</th>
                    <th className="px-3 py-2.5">P(Recovery)</th>
                    <th className="px-3 py-2.5">Cost</th>
                    <th className="px-3 py-2.5">Expected Value</th>
                    <th className="px-3.5 py-2.5">Policy Eligibility</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EEF0FF]">
                  {preds.map((p) => (
                    <tr key={p.id}>
                      <td className="px-3.5 py-2.5 font-semibold text-[#171A2B]">
                        {formatLabel(p.action_type)}
                      </td>
                      <td className="px-3 py-2.5 font-mono tabular-nums">
                        {formatPercent(p.probability * 100, 1)}
                      </td>
                      <td className="px-3 py-2.5 font-mono tabular-nums text-[#4E5573]">
                        {formatINR(p.action_cost)}
                      </td>
                      <td className="px-3 py-2.5 font-mono font-semibold tabular-nums text-[#171A2B]">
                        {formatINR(p.expected_value)}
                      </td>
                      <td className="px-3.5 py-2.5">
                        <StatusBadge
                          value={p.eligible ? "allowed" : "denied"}
                          label={p.eligible ? "Eligible" : "Blocked"}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
