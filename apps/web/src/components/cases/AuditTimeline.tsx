"use client";

import React from "react";
import { Clock } from "lucide-react";
import { formatLabel, formatTimestampIST } from "@/lib/format";
import type { TimelineEventItem } from "@/lib/api/types";

export function AuditTimeline({ events }: { events: TimelineEventItem[] }) {
  return (
    <section className="stitch-card p-5 sm:p-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-bold text-[#171A2B]">Case Audit Timeline</h2>
          <p className="text-xs text-[#4E5573]">
            Immutable chronological trace of diagnosis, ML scoring, policy checks, execution, and verification
          </p>
        </div>
        <span className="font-mono text-xs text-[#767E9D]">{events.length} events</span>
      </div>

      {events.length === 0 ? (
        <p className="mt-4 text-sm text-[#767E9D]">No audit timeline events recorded yet.</p>
      ) : (
        <ol className="mt-5 space-y-4 border-l-2 border-[#D2D7F0] pl-5">
          {events.map((ev) => (
            <li key={ev.id} className="relative">
              <span className="absolute -left-[27px] top-1 flex h-3.5 w-3.5 items-center justify-center rounded-full border-2 border-[#5145FF] bg-white" />
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-sm font-semibold text-[#171A2B]">
                  {formatLabel(ev.action)}
                </span>
                <span className="inline-flex items-center gap-1 font-mono text-[11px] text-[#767E9D]">
                  <Clock className="h-3 w-3" />
                  {formatTimestampIST(ev.created_at)}
                </span>
              </div>
              <p className="mt-0.5 font-mono text-xs text-[#5145FF]">{ev.actor}</p>
              {Object.keys(ev.decision_summary || {}).length > 0 ? (
                <pre className="mt-2 overflow-x-auto rounded-xl border border-[#E4E8FF] bg-[#F7F8FF] p-2.5 font-mono text-[11px] text-[#4E5573]">
                  {JSON.stringify(ev.decision_summary, null, 2)}
                </pre>
              ) : null}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
