"use client";

import React from "react";
import { ArrowUpDown, Search } from "lucide-react";
import type { CaseSearchParams } from "@/lib/api/cases";
import { formatLabel } from "@/lib/format";

interface CasesFilterBarProps {
  params: CaseSearchParams;
  failureReasons: string[];
  onChange: (patch: Partial<CaseSearchParams>) => void;
}

const STATUS_OPTIONS = [
  "all",
  "open",
  "deferred",
  "escalated",
  "recovered",
  "stopped",
  "expired",
];

export function CasesFilterBar({
  params,
  failureReasons,
  onChange,
}: CasesFilterBarProps) {
  const nextSortDir = params.sort_dir === "asc" ? "desc" : "asc";

  return (
    <div className="stitch-card flex flex-col gap-3 p-4 lg:flex-row lg:items-center lg:justify-between">
      <div className="relative flex-1">
        <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#767E9D]" />
        <input
          type="search"
          value={params.search ?? ""}
          onChange={(e) => onChange({ search: e.target.value })}
          placeholder="Search case ID, customer, bank, or error code..."
          className="w-full rounded-xl border border-[#D2D7F0] bg-[#F7F8FF] py-2 pl-10 pr-4 text-sm text-[#171A2B] placeholder-[#767E9D] outline-none transition focus:border-[#5145FF] focus:bg-white"
        />
      </div>

      <div className="flex flex-wrap items-center gap-2.5">
        <select
          aria-label="Filter by case status"
          value={params.status ?? "all"}
          onChange={(e) => onChange({ status: e.target.value })}
          className="rounded-xl border border-[#D2D7F0] bg-[#F7F8FF] px-3.5 py-2 text-sm text-[#171A2B] outline-none transition focus:border-[#5145FF]"
        >
          {STATUS_OPTIONS.map((st) => (
            <option key={st} value={st}>
              {st === "all" ? "All Statuses" : formatLabel(st)}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by failure reason"
          value={params.failure_reason ?? "all"}
          onChange={(e) => onChange({ failure_reason: e.target.value })}
          className="rounded-xl border border-[#D2D7F0] bg-[#F7F8FF] px-3.5 py-2 text-sm text-[#171A2B] outline-none transition focus:border-[#5145FF]"
        >
          <option value="all">All Failure Reasons</option>
          {failureReasons.map((reason) => (
            <option key={reason} value={reason}>
              {reason}
            </option>
          ))}
        </select>

        <button
          type="button"
          onClick={() =>
            onChange({
              sort_by: "amount",
              sort_dir: params.sort_by === "amount" ? nextSortDir : "desc",
            })
          }
          className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-sm font-medium transition ${
            params.sort_by === "amount"
              ? "border-[#5145FF] bg-[#EEF0FF] text-[#5145FF]"
              : "border-[#D2D7F0] bg-[#F7F8FF] text-[#4E5573] hover:bg-[#EEF0FF]"
          }`}
        >
          <ArrowUpDown className="h-3.5 w-3.5" />
          Amount {params.sort_by === "amount" ? `(${params.sort_dir?.toUpperCase()})` : ""}
        </button>
      </div>
    </div>
  );
}
