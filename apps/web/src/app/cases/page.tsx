"use client";

import React from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight, Inbox, RefreshCw } from "lucide-react";
import { useRecoveryCases } from "@/hooks/useRecoveryCases";
import { PageTransition } from "@/components/motion/PageTransition";
import { CasesFilterBar } from "@/components/cases/CasesFilterBar";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { formatINR, formatLabel, formatPercent, formatTimestampIST } from "@/lib/format";

export default function RecoveryCasesPage() {
  const { params, updateParams, data, loading, error, reload } = useRecoveryCases();

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const page = data?.page ?? 1;
  const pages = data?.pages ?? 1;

  return (
    <PageTransition className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold text-[#171A2B]">Recovery Cases</h1>
            <span className="rounded-full border border-[#D2D7F0] bg-white px-3 py-0.5 font-mono text-xs font-semibold text-[#5145FF]">
              {loading ? "..." : `${total} total`}
            </span>
          </div>
          <p className="mt-1 text-sm text-[#4E5573]">
            Live database cases with payment diagnostics, ML probabilities, policy outcomes, and verification state.
          </p>
        </div>

        <button
          type="button"
          onClick={reload}
          disabled={loading}
          className="inline-flex items-center gap-2 self-start rounded-xl border border-[#D2D7F0] bg-white px-4 py-2 text-sm font-medium text-[#171A2B] shadow-xs transition hover:bg-[#EEF0FF] disabled:opacity-60"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      <CasesFilterBar
        params={params}
        failureReasons={data?.failure_reasons ?? []}
        onChange={updateParams}
      />

      {error ? <ErrorState message={error} onRetry={reload} /> : null}

      {!loading && !error && items.length === 0 ? (
        <EmptyState
          icon={Inbox}
          title="No Matching Recovery Cases"
          description="Adjust your search/filter criteria, or run a synthetic demo batch from the Overview page."
          action={
            <button
              type="button"
              onClick={() =>
                updateParams({ search: "", status: "all", failure_reason: "all", page: 1 })
              }
              className="rounded-xl bg-[#5145FF] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#4236EB]"
            >
              Reset Filters
            </button>
          }
        />
      ) : (
        <div className="stitch-card overflow-hidden">
          {/* Desktop Table */}
          <div className="hidden overflow-x-auto md:block">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#F7F8FF] text-[11px] font-semibold uppercase tracking-wider text-[#767E9D]">
                <tr>
                  <th className="px-5 py-3.5">Case ID</th>
                  <th className="px-4 py-3.5">Customer &amp; Bank</th>
                  <th className="px-4 py-3.5">Amount</th>
                  <th className="px-4 py-3.5">Failure Reason</th>
                  <th className="px-4 py-3.5">ML Prob</th>
                  <th className="px-4 py-3.5">Latest Action</th>
                  <th className="px-4 py-3.5">Status</th>
                  <th className="px-5 py-3.5 text-right">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EEF0FF]">
                {loading
                  ? Array.from({ length: 8 }).map((_, i) => (
                      <tr key={i}>
                        <td colSpan={8} className="px-5 py-4">
                          <div className="h-5 w-full animate-pulse rounded bg-[#EEF0FF]" />
                        </td>
                      </tr>
                    ))
                  : items.map((c) => (
                      <tr key={c.id} className="transition hover:bg-[#EEF0FF]/45">
                        <td className="px-5 py-3.5 font-mono text-xs font-semibold text-[#5145FF]">
                          <Link href={`/cases/${c.id}`} className="hover:underline">
                            #{c.id}
                          </Link>
                        </td>
                        <td className="px-4 py-3.5">
                          <Link
                            href={`/cases/${c.id}`}
                            className="font-medium text-[#171A2B] hover:text-[#5145FF]"
                          >
                            {c.customer_name}
                          </Link>
                          <div className="text-xs text-[#767E9D]">
                            {c.bank || "—"} · {formatLabel(c.payment_method)}
                            {c.customer_opted_out ? " · Opted Out" : ""}
                          </div>
                        </td>
                        <td className="px-4 py-3.5 font-mono font-semibold text-[#171A2B] tabular-nums">
                          {formatINR(c.amount)}
                        </td>
                        <td className="px-4 py-3.5 text-xs text-[#4E5573]">
                          {c.error_code || formatLabel(c.failure_category)}
                        </td>
                        <td className="px-4 py-3.5 font-mono text-xs text-[#171A2B]">
                          {c.recovery_probability !== null
                            ? formatPercent(c.recovery_probability * 100, 0)
                            : "—"}
                        </td>
                        <td className="px-4 py-3.5 text-xs">
                          <span className="font-medium text-[#171A2B]">
                            {formatLabel(c.latest_action)}
                          </span>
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

          {/* Mobile Card List */}
          <div className="divide-y divide-[#EEF0FF] md:hidden">
            {loading
              ? Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="p-4">
                    <div className="h-20 animate-pulse rounded-xl bg-[#EEF0FF]" />
                  </div>
                ))
              : items.map((c) => (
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
                      {c.bank || "—"} · {c.error_code || formatLabel(c.failure_category)} ·{" "}
                      {formatLabel(c.latest_action)}
                    </p>
                  </Link>
                ))}
          </div>

          {/* Pagination Footer */}
          <div className="flex items-center justify-between border-t border-[#E4E8FF] bg-[#F7F8FF]/60 px-5 py-3 text-xs text-[#4E5573]">
            <span className="font-mono">
              Page {page} of {pages} ({total} cases)
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1 || loading}
                onClick={() => updateParams({ page: page - 1 })}
                className="inline-flex items-center gap-1 rounded-lg border border-[#D2D7F0] bg-white px-3 py-1.5 font-medium text-[#171A2B] transition hover:bg-[#EEF0FF] disabled:opacity-45"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Prev
              </button>
              <button
                type="button"
                disabled={page >= pages || loading}
                onClick={() => updateParams({ page: page + 1 })}
                className="inline-flex items-center gap-1 rounded-lg border border-[#D2D7F0] bg-white px-3 py-1.5 font-medium text-[#171A2B] transition hover:bg-[#EEF0FF] disabled:opacity-45"
              >
                Next
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      )}
    </PageTransition>
  );
}
