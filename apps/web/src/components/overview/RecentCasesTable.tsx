"use client";

import React from "react";
import Link from "next/link";
import { ArrowRight, Inbox } from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { EmptyState } from "@/components/ui/EmptyState";
import { formatINR, formatLabel, formatTimestampIST } from "@/lib/format";
import type { EnrichedCaseItem } from "@/lib/api/types";

export function RecentCasesTable({
  cases,
  loading,
  onRunSimulation,
}: {
  cases: EnrichedCaseItem[];
  loading: boolean;
  onRunSimulation?: () => void;
}) {
  if (!loading && cases.length === 0) {
    return (
      <EmptyState
        icon={Inbox}
        title="No Recovery Cases in Database"
        description="The live database currently contains 0 recovery cases. Run a synthetic demo batch to generate cases and watch the full AI recovery + verification pipeline."
        action={
          onRunSimulation ? (
            <button
              type="button"
              onClick={onRunSimulation}
              className="rounded-xl bg-[#5145FF] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#4236EB]"
            >
              Run Demo Simulation
            </button>
          ) : undefined
        }
      />
    );
  }

  return (
    <div className="stitch-card overflow-hidden">
      <div className="flex items-center justify-between border-b border-[#E4E8FF] px-5 py-4 sm:px-6">
        <div>
          <h2 className="text-base font-bold text-[#171A2B]">Recent Recovery Cases</h2>
          <p className="text-xs text-[#4E5573]">Click any case to inspect ML predictions, policy barrier, and audit ledger</p>
        </div>
        <Link
          href="/cases"
          className="inline-flex items-center gap-1 text-xs font-semibold text-[#5145FF] hover:underline"
        >
          View All Cases
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>

      {/* Desktop Table */}
      <div className="hidden overflow-x-auto md:block">
        <table className="w-full text-left text-sm">
          <thead className="bg-[#F7F8FF] text-[11px] font-semibold uppercase tracking-wider text-[#767E9D]">
            <tr>
              <th className="px-5 py-3">Case</th>
              <th className="px-4 py-3">Customer</th>
              <th className="px-4 py-3">Amount</th>
              <th className="px-4 py-3">Failure</th>
              <th className="px-4 py-3">Action</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-5 py-3 text-right">Created</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#EEF0FF]">
            {loading
              ? Array.from({ length: 5 }).map((_, i) => (
                  <tr key={i}>
                    <td colSpan={7} className="px-5 py-3.5">
                      <div className="h-5 w-full animate-pulse rounded bg-[#EEF0FF]" />
                    </td>
                  </tr>
                ))
              : cases.map((c) => (
                  <tr
                    key={c.id}
                    className="transition-colors hover:bg-[#EEF0FF]/45"
                  >
                    <td className="px-5 py-3.5 font-mono text-xs font-semibold text-[#5145FF]">
                      <Link href={`/cases/${c.id}`} className="hover:underline">
                        #{c.id}
                      </Link>
                    </td>
                    <td className="px-4 py-3.5">
                      <Link href={`/cases/${c.id}`} className="font-medium text-[#171A2B] hover:text-[#5145FF]">
                        {c.customer_name}
                      </Link>
                      <div className="text-xs text-[#767E9D]">
                        {c.bank || "—"} · {formatLabel(c.payment_method)}
                      </div>
                    </td>
                    <td className="px-4 py-3.5 font-mono font-semibold text-[#171A2B] tabular-nums">
                      {formatINR(c.amount)}
                    </td>
                    <td className="px-4 py-3.5 text-xs text-[#4E5573]">
                      {c.error_code || formatLabel(c.failure_category)}
                    </td>
                    <td className="px-4 py-3.5 text-xs font-medium text-[#171A2B]">
                      {formatLabel(c.latest_action)}
                    </td>
                    <td className="px-4 py-3.5">
                      <StatusBadge value={c.status} />
                    </td>
                    <td className="px-5 py-3.5 text-right font-mono text-xs text-[#767E9D]">
                      {formatTimestampIST(c.created_at)}
                    </td>
                  </tr>
                ))}
          </tbody>
        </table>
      </div>

      {/* Mobile Cards */}
      <div className="divide-y divide-[#EEF0FF] md:hidden">
        {loading
          ? Array.from({ length: 3 }).map((_, i) => (
              <div key={i} className="p-4">
                <div className="h-16 animate-pulse rounded-xl bg-[#EEF0FF]" />
              </div>
            ))
          : cases.map((c) => (
              <Link
                key={c.id}
                href={`/cases/${c.id}`}
                className="block p-4 transition hover:bg-[#EEF0FF]/45"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-bold text-[#5145FF]">#{c.id}</span>
                  <StatusBadge value={c.status} />
                </div>
                <div className="mt-1.5 flex items-baseline justify-between gap-2">
                  <span className="font-semibold text-[#171A2B]">{c.customer_name}</span>
                  <span className="font-mono text-sm font-bold text-[#171A2B]">
                    {formatINR(c.amount)}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[#767E9D]">
                  {c.error_code || formatLabel(c.failure_category)} · {formatLabel(c.latest_action)}
                </p>
              </Link>
            ))}
      </div>
    </div>
  );
}
