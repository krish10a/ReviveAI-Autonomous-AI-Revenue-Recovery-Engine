"use client";

import React from "react";
import Link from "next/link";
import { ArrowRight, ShieldAlert, ShieldCheck } from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { formatINR, formatLabel } from "@/lib/format";
import type { RecentDecisionItem } from "@/lib/api/types";

export function RecentDecisionsList({
  decisions,
  loading,
}: {
  decisions: RecentDecisionItem[];
  loading: boolean;
}) {
  return (
    <div className="stitch-card flex flex-col p-5 sm:p-6">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-bold text-[#171A2B]">Recent AI Decisions</h2>
          <p className="text-xs text-[#4E5573]">Latest Policy Barrier evaluations from DB</p>
        </div>
        <Link
          href="/policy-lab"
          className="inline-flex items-center gap-1 text-xs font-semibold text-[#5145FF] hover:underline"
        >
          Policy Lab
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>

      <div className="mt-4 flex-1 space-y-2.5">
        {loading ? (
          Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-16 animate-pulse rounded-xl bg-[#EEF0FF]" />
          ))
        ) : decisions.length === 0 ? (
          <div className="flex h-48 items-center justify-center rounded-xl border border-dashed border-[#D2D7F0] bg-[#F7F8FF] p-4 text-center text-xs text-[#767E9D]">
            No policy decisions recorded yet. Run Demo Simulation to generate live decision traces.
          </div>
        ) : (
          decisions.slice(0, 6).map((d) => {
            const allowed = d.policy_result.toLowerCase() === "allowed";
            return (
              <Link
                key={d.id}
                href={`/cases/${d.case_id}`}
                className="flex items-start justify-between gap-3 rounded-xl border border-[#E4E8FF] bg-[#F7F8FF]/70 p-3 transition hover:border-[#5145FF]/40 hover:bg-[#EEF0FF]/60"
              >
                <div className="flex items-start gap-2.5 min-w-0">
                  <div
                    className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${
                      allowed ? "bg-[#ECFDF5] text-[#10B981]" : "bg-[#FFF1F2] text-[#F43F5E]"
                    }`}
                  >
                    {allowed ? (
                      <ShieldCheck className="h-4 w-4" />
                    ) : (
                      <ShieldAlert className="h-4 w-4" />
                    )}
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span className="font-mono text-xs font-semibold text-[#171A2B]">
                        #{d.case_id}
                      </span>
                      <span className="truncate text-xs font-medium text-[#4E5573]">
                        {d.customer_name}
                      </span>
                    </div>
                    <p className="mt-0.5 truncate text-xs text-[#767E9D]">
                      {formatLabel(d.proposed_action)} · {formatLabel(d.rule_name)}
                    </p>
                  </div>
                </div>

                <div className="flex flex-col items-end gap-1 shrink-0">
                  <StatusBadge value={d.policy_result} />
                  <span className="font-mono text-[11px] font-medium text-[#4E5573]">
                    {formatINR(d.amount, 0)}
                  </span>
                </div>
              </Link>
            );
          })
        )}
      </div>
    </div>
  );
}
