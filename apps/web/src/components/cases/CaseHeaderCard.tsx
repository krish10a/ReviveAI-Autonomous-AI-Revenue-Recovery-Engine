"use client";

import React, { useState } from "react";
import Link from "next/link";
import { motion } from "motion/react";
import {
  ArrowLeft,
  Brain,
  Play,
  ShieldAlert,
  Ban,
} from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { formatINR, formatLabel, formatTimestampIST } from "@/lib/format";
import type { CaseDetailResponse } from "@/lib/api/types";

interface CaseHeaderCardProps {
  detail: CaseDetailResponse;
  mutating: string | null;
  onAction: (action: "evaluate" | "execute" | "escalate" | "stop") => Promise<void>;
}

export function CaseHeaderCard({ detail, mutating, onAction }: CaseHeaderCardProps) {
  const [confirmTarget, setConfirmTarget] = useState<"escalate" | "stop" | null>(null);
  const c = detail.case;
  const cust = detail.customer;
  const pay = detail.payment;

  const isTerminal = ["recovered", "stopped", "expired"].includes(
    (c.status || "").toLowerCase()
  );

  const handleConfirm = async () => {
    if (!confirmTarget) return;
    await onAction(confirmTarget);
    setConfirmTarget(null);
  };

  return (
    <div className="space-y-4">
      <Link
        href="/cases"
        className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#5145FF] hover:underline"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Recovery Cases
      </Link>

      <div className="stitch-card p-5 sm:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-2xl font-bold text-[#171A2B]">
                Case <span className="font-mono text-[#5145FF]">#{c.id}</span>
              </h1>
              <StatusBadge value={c.status} />
              {cust.opted_out ? (
                <StatusBadge value="stopped" label="Customer Opted Out" />
              ) : null}
              {c.scenario_key ? (
                <span className="rounded-full border border-[#D2D7F0] bg-[#EEF0FF] px-2.5 py-0.5 font-mono text-[11px] font-medium text-[#4E5573]">
                  {c.scenario_key}
                </span>
              ) : null}
            </div>
            <p className="mt-1.5 text-sm text-[#4E5573]">
              Customer <strong className="text-[#171A2B]">{cust.name}</strong> · Created{" "}
              <span className="font-mono text-xs">{formatTimestampIST(c.created_at)}</span>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <motion.button
              type="button"
              whileTap={{ scale: 0.97 }}
              disabled={Boolean(mutating) || isTerminal}
              onClick={() => onAction("evaluate")}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#D2D7F0] bg-white px-3.5 py-2 text-xs font-semibold text-[#171A2B] transition hover:bg-[#EEF0FF] disabled:opacity-45"
            >
              <Brain className="h-3.5 w-3.5 text-[#5145FF]" />
              {mutating === "evaluate" ? "Evaluating..." : "Run Evaluation"}
            </motion.button>

            <motion.button
              type="button"
              whileTap={{ scale: 0.97 }}
              disabled={Boolean(mutating) || isTerminal}
              onClick={() => onAction("execute")}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#5145FF] px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-[#4236EB] disabled:opacity-45"
            >
              <Play className="h-3.5 w-3.5" />
              {mutating === "execute" ? "Executing..." : "Execute Approved Action"}
            </motion.button>

            <button
              type="button"
              disabled={Boolean(mutating) || isTerminal || c.status === "escalated"}
              onClick={() => setConfirmTarget("escalate")}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#8B5CF6]/35 bg-[#F5F3FF] px-3.5 py-2 text-xs font-semibold text-[#6D28D9] transition hover:bg-[#EDE9FE] disabled:opacity-45"
            >
              <ShieldAlert className="h-3.5 w-3.5" />
              Escalate
            </button>

            <button
              type="button"
              disabled={Boolean(mutating) || isTerminal}
              onClick={() => setConfirmTarget("stop")}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#F43F5E]/35 bg-[#FFF1F2] px-3.5 py-2 text-xs font-semibold text-[#BE123C] transition hover:bg-[#FFE4E6] disabled:opacity-45"
            >
              <Ban className="h-3.5 w-3.5" />
              Stop Recovery
            </button>
          </div>
        </div>

        {/* 4-column Payment & Customer Attributes */}
        <div className="mt-5 grid grid-cols-2 gap-4 border-t border-[#E4E8FF] pt-4 lg:grid-cols-4">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#767E9D]">
              Payment Amount
            </p>
            <p className="mt-1 font-mono text-lg font-bold text-[#171A2B] tabular-nums">
              {formatINR(pay.amount)}
            </p>
            <p className="font-mono text-xs text-[#767E9D]">
              {pay.razorpay_payment_id || `Payment #${pay.id}`}
            </p>
          </div>

          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#767E9D]">
              Method &amp; Bank
            </p>
            <p className="mt-1 text-sm font-semibold text-[#171A2B]">
              {formatLabel(pay.method)} · {pay.bank || "—"}
            </p>
            <p className="text-xs text-[#767E9D]">
              Payment Status: <span className="font-mono">{formatLabel(pay.status)}</span>
            </p>
          </div>

          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#767E9D]">
              Failure Reason
            </p>
            <p className="mt-1 font-mono text-sm font-semibold text-[#BE123C]">
              {pay.error_code || "—"}
            </p>
            <p className="truncate text-xs text-[#767E9D]">
              {pay.error_description || formatLabel(c.failure_category)}
            </p>
          </div>

          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#767E9D]">
              Retry Attempts
            </p>
            <p className="mt-1 font-mono text-lg font-bold text-[#171A2B] tabular-nums">
              {c.attempt_count} / 3
            </p>
            <p className="text-xs text-[#767E9D]">Max 3 automated retries</p>
          </div>
        </div>
      </div>

      <ConfirmDialog
        open={confirmTarget !== null}
        title={
          confirmTarget === "stop"
            ? `Stop Recovery on Case #${c.id}?`
            : `Escalate Case #${c.id} to Human Operations?`
        }
        description={
          confirmTarget === "stop"
            ? "This permanently terminates automated recovery for this case and writes an immutable audit log entry."
            : "This routes the case to the human operations queue and pauses autonomous execution."
        }
        confirmLabel={confirmTarget === "stop" ? "Stop Recovery" : "Escalate Case"}
        tone={confirmTarget === "stop" ? "danger" : "primary"}
        loading={Boolean(mutating)}
        onConfirm={handleConfirm}
        onCancel={() => setConfirmTarget(null)}
      />
    </div>
  );
}
