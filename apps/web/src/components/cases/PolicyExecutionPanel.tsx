"use client";

import React from "react";
import { motion } from "motion/react";
import { ArrowDown, CheckCircle2, Clock, ShieldCheck, ShieldX, Wallet } from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { formatINR, formatLabel, formatTimestampIST } from "@/lib/format";
import type { CaseDetailResponse } from "@/lib/api/types";

export function PolicyExecutionPanel({ detail }: { detail: CaseDetailResponse }) {
  const pd = detail.policy_decision;
  const act = detail.latest_action;
  const verif = detail.verification;

  return (
    <div className="space-y-6">
      {/* AI Proposal -> Policy Barrier -> Final Action */}
      <section className="stitch-card p-5 sm:p-6">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            {pd?.allowed ? (
              <ShieldCheck className="h-5 w-5 text-[#10B981]" />
            ) : (
              <ShieldX className="h-5 w-5 text-[#F43F5E]" />
            )}
            <h2 className="text-base font-bold text-[#171A2B]">Policy Barrier</h2>
          </div>
          {pd ? <StatusBadge value={pd.result} /> : null}
        </div>

        {pd ? (
          <div className="mt-4 space-y-2.5">
            <div className="rounded-xl border border-[#E4E8FF] bg-[#F7F8FF] p-3">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#767E9D]">
                1. AI Proposed Action
              </p>
              <p className="mt-0.5 text-sm font-bold text-[#171A2B]">
                {formatLabel(pd.proposed_action)}
              </p>
            </div>

            <div className="flex justify-center text-[#767E9D]">
              <ArrowDown className="h-4 w-4" />
            </div>

            <div
              className={`rounded-xl border p-3 ${
                pd.allowed
                  ? "border-[#10B981]/30 bg-[#ECFDF5]/60"
                  : "border-[#F43F5E]/30 bg-[#FFF1F2]/70"
              }`}
            >
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#767E9D]">
                2. Guardrail Evaluated ({formatLabel(pd.rule_name)})
              </p>
              <p className="mt-0.5 text-xs font-medium text-[#171A2B]">
                {pd.reason || "Evaluated against 8 deterministic policy rules."}
              </p>
            </div>

            <div className="flex justify-center text-[#767E9D]">
              <ArrowDown className="h-4 w-4" />
            </div>

            <div className="rounded-xl border border-[#5145FF]/25 bg-[#EEF0FF]/70 p-3">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#5145FF]">
                3. Final Bounded Action
              </p>
              <p className="mt-0.5 text-sm font-bold text-[#171A2B]">
                {formatLabel(pd.final_action)}
              </p>
            </div>
          </div>
        ) : (
          <p className="mt-3 text-sm text-[#767E9D]">
            No policy evaluation recorded yet.
          </p>
        )}
      </section>

      {/* Execution & Independent Verification + Financial Ledger */}
      <section className="stitch-card p-5 sm:p-6">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Wallet className="h-5 w-5 text-[#10B981]" />
            <h2 className="text-base font-bold text-[#171A2B]">
              Execution &amp; Verification
            </h2>
          </div>
          <StatusBadge value={verif.status} />
        </div>

        <div className="mt-4 space-y-3 text-xs">
          {act ? (
            <div className="rounded-xl bg-[#F7F8FF] p-3.5 space-y-1.5">
              <div className="flex justify-between">
                <span className="text-[#767E9D]">Selected Action</span>
                <span className="font-semibold text-[#171A2B]">{formatLabel(act.action_type)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#767E9D]">Execution Mode</span>
                <span className="font-mono text-[#5145FF]">{act.execution_mode || "—"}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#767E9D]">Action Status</span>
                <StatusBadge value={act.status} />
              </div>
              {act.scheduled_at ? (
                <div className="flex justify-between">
                  <span className="text-[#767E9D]">Scheduled Window</span>
                  <span className="font-mono text-[#171A2B]">
                    {formatTimestampIST(act.scheduled_at)}
                  </span>
                </div>
              ) : null}
            </div>
          ) : (
            <p className="text-[#767E9D]">No action executed yet.</p>
          )}

          {verif.status === "verified" && verif.ledger ? (
            <motion.div
              initial={{ opacity: 0, scale: 0.98 }}
              animate={{ opacity: 1, scale: 1 }}
              className="rounded-xl border border-[#10B981]/35 bg-[#ECFDF5] p-4 space-y-2"
            >
              <div className="flex items-center gap-2 font-semibold text-[#047857]">
                <CheckCircle2 className="h-4 w-4" />
                Independent Capture Proof Verified
              </div>
              <div className="grid grid-cols-3 gap-2 pt-1 font-mono">
                <div>
                  <span className="block text-[10px] text-[#047857]/80">GROSS</span>
                  <span className="font-bold text-[#171A2B]">
                    {formatINR(verif.ledger.gross_amount)}
                  </span>
                </div>
                <div>
                  <span className="block text-[10px] text-[#047857]/80">COST</span>
                  <span className="font-bold text-[#171A2B]">
                    {formatINR(verif.ledger.action_cost)}
                  </span>
                </div>
                <div>
                  <span className="block text-[10px] text-[#047857]/80">NET</span>
                  <span className="font-bold text-[#047857]">
                    {formatINR(verif.ledger.net_recovered)}
                  </span>
                </div>
              </div>
              <p className="font-mono text-[11px] text-[#047857]">
                Ref: {verif.ledger.provider_reference || "—"}
              </p>
            </motion.div>
          ) : verif.status === "deferred" ? (
            <div className="flex items-center gap-2 rounded-xl border border-[#F59E0B]/35 bg-[#FFFBEB] p-3 text-[#B45309]">
              <Clock className="h-4 w-4 shrink-0" />
              Case deferred by policy cooldown / outage / quiet hours.
            </div>
          ) : null}
        </div>
      </section>
    </div>
  );
}
