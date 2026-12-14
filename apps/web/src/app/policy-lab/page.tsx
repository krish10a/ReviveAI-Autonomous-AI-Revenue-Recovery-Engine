"use client";

import React, { useEffect, useState } from "react";
import { motion } from "motion/react";
import { Play, ShieldAlert, ShieldCheck } from "lucide-react";
import { usePolicyLab } from "@/hooks/usePolicyLab";
import { analyticsApi } from "@/lib/api/analytics";
import { PageTransition } from "@/components/motion/PageTransition";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ErrorState } from "@/components/ui/ErrorState";
import { formatLabel } from "@/lib/format";
import type { PolicyGuardrailStat, PolicyLabSimulateRequest } from "@/lib/api/types";

const INITIAL_FORM: PolicyLabSimulateRequest = {
  payment_amount: 2499,
  amount_ceiling: 10000,
  max_retries: 3,
  retry_count: 1,
  customer_opted_out: false,
  simulate_bank_outage: false,
  contact_hour_ist: 14,
  last_contact_hours_ago: 4,
  already_captured: false,
  case_age_hours: 2,
  proposed_action: "retry",
};

export default function PolicyLabPage() {
  const [form, setForm] = useState<PolicyLabSimulateRequest>(INITIAL_FORM);
  const [guardrails, setGuardrails] = useState<PolicyGuardrailStat[]>([]);
  const { result, loading, error, evaluate } = usePolicyLab();

  useEffect(() => {
    const controller = new AbortController();
    analyticsApi
      .getOverview(controller.signal)
      .then((ov) => setGuardrails(ov.policy_guardrails || []))
      .catch(() => {});
    return () => controller.abort();
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await evaluate(form);
    } catch {
      // handled by hook error state
    }
  };

  return (
    <PageTransition className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[#171A2B]">Policy Lab</h1>
          <p className="mt-1 text-sm text-[#4E5573]">
            Evaluate proposed recovery actions against all 8 deterministic backend guardrails without mutating DB or moving funds.
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 self-start rounded-full border border-[#10B981]/30 bg-[#ECFDF5] px-3.5 py-1.5 font-mono text-xs font-semibold text-[#047857]">
          <ShieldCheck className="h-4 w-4" />
          SAFE SANDBOX — NO FINANCIAL EXECUTION
        </span>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Simulator Controls */}
        <form onSubmit={handleSubmit} className="stitch-card p-5 sm:p-6 lg:col-span-6 space-y-4">
          <h2 className="text-base font-bold text-[#171A2B]">Simulation Parameters</h2>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block text-xs font-semibold text-[#4E5573]">
              Proposed AI Action
              <select
                value={form.proposed_action}
                onChange={(e) => setForm({ ...form, proposed_action: e.target.value })}
                className="mt-1.5 w-full rounded-xl border border-[#D2D7F0] bg-[#F7F8FF] px-3 py-2 text-sm text-[#171A2B]"
              >
                <option value="retry">Retry Payment</option>
                <option value="generate_payment_link">Generate Payment Link</option>
                <option value="send_notification">Send Notification</option>
                <option value="wait">Wait / Defer</option>
                <option value="escalate">Escalate</option>
                <option value="stop">Stop</option>
              </select>
            </label>

            <label className="block text-xs font-semibold text-[#4E5573]">
              Payment Amount (₹)
              <input
                type="number"
                min={1}
                step="1"
                value={form.payment_amount}
                onChange={(e) => setForm({ ...form, payment_amount: Number(e.target.value) })}
                className="mt-1.5 w-full rounded-xl border border-[#D2D7F0] bg-[#F7F8FF] px-3 py-2 font-mono text-sm text-[#171A2B]"
              />
            </label>

            <label className="block text-xs font-semibold text-[#4E5573]">
              Merchant Ceiling (₹)
              <input
                type="number"
                min={100}
                step="100"
                value={form.amount_ceiling}
                onChange={(e) => setForm({ ...form, amount_ceiling: Number(e.target.value) })}
                className="mt-1.5 w-full rounded-xl border border-[#D2D7F0] bg-[#F7F8FF] px-3 py-2 font-mono text-sm text-[#171A2B]"
              />
            </label>

            <label className="block text-xs font-semibold text-[#4E5573]">
              Local Contact Hour (IST 0–23)
              <input
                type="number"
                min={0}
                max={23}
                value={form.contact_hour_ist}
                onChange={(e) => setForm({ ...form, contact_hour_ist: Number(e.target.value) })}
                className="mt-1.5 w-full rounded-xl border border-[#D2D7F0] bg-[#F7F8FF] px-3 py-2 font-mono text-sm text-[#171A2B]"
              />
            </label>

            <label className="block text-xs font-semibold text-[#4E5573]">
              Previous Retries (Max 3)
              <input
                type="number"
                min={0}
                max={10}
                value={form.retry_count}
                onChange={(e) => setForm({ ...form, retry_count: Number(e.target.value) })}
                className="mt-1.5 w-full rounded-xl border border-[#D2D7F0] bg-[#F7F8FF] px-3 py-2 font-mono text-sm text-[#171A2B]"
              />
            </label>

            <label className="block text-xs font-semibold text-[#4E5573]">
              Last Contact (Hours Ago)
              <input
                type="number"
                min={0}
                step="0.5"
                value={form.last_contact_hours_ago ?? 4}
                onChange={(e) =>
                  setForm({ ...form, last_contact_hours_ago: Number(e.target.value) })
                }
                className="mt-1.5 w-full rounded-xl border border-[#D2D7F0] bg-[#F7F8FF] px-3 py-2 font-mono text-sm text-[#171A2B]"
              />
            </label>

            <label className="block text-xs font-semibold text-[#4E5573]">
              Case Age (Hours, Expiry 48h)
              <input
                type="number"
                min={0}
                step="1"
                value={form.case_age_hours}
                onChange={(e) => setForm({ ...form, case_age_hours: Number(e.target.value) })}
                className="mt-1.5 w-full rounded-xl border border-[#D2D7F0] bg-[#F7F8FF] px-3 py-2 font-mono text-sm text-[#171A2B]"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 gap-2.5 pt-2 sm:grid-cols-3">
            <label className="flex items-center gap-2 rounded-xl border border-[#D2D7F0] bg-[#F7F8FF] px-3 py-2 text-xs font-medium text-[#171A2B]">
              <input
                type="checkbox"
                checked={form.customer_opted_out}
                onChange={(e) => setForm({ ...form, customer_opted_out: e.target.checked })}
                className="h-4 w-4 accent-[#5145FF]"
              />
              Customer Opt-Out
            </label>

            <label className="flex items-center gap-2 rounded-xl border border-[#D2D7F0] bg-[#F7F8FF] px-3 py-2 text-xs font-medium text-[#171A2B]">
              <input
                type="checkbox"
                checked={form.simulate_bank_outage}
                onChange={(e) => setForm({ ...form, simulate_bank_outage: e.target.checked })}
                className="h-4 w-4 accent-[#5145FF]"
              />
              Bank Outage (&gt;30%)
            </label>

            <label className="flex items-center gap-2 rounded-xl border border-[#D2D7F0] bg-[#F7F8FF] px-3 py-2 text-xs font-medium text-[#171A2B]">
              <input
                type="checkbox"
                checked={form.already_captured}
                onChange={(e) => setForm({ ...form, already_captured: e.target.checked })}
                className="h-4 w-4 accent-[#5145FF]"
              />
              Already Captured
            </label>
          </div>

          <motion.button
            type="submit"
            whileHover={{ scale: 1.01 }}
            whileTap={{ scale: 0.98 }}
            disabled={loading}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#5145FF] px-5 py-2.5 text-sm font-semibold text-white shadow-md shadow-[#5145FF]/20 transition hover:bg-[#4236EB] disabled:opacity-60"
          >
            <Play className="h-4 w-4" />
            {loading ? "Evaluating Guardrails..." : "Run Policy Evaluation"}
          </motion.button>
        </form>

        {/* Decision Output */}
        <div className="stitch-card p-5 sm:p-6 lg:col-span-6 flex flex-col justify-between">
          <div>
            <h2 className="text-base font-bold text-[#171A2B]">Backend Policy Evaluation</h2>
            <p className="text-xs text-[#4E5573]">
              Live response from <code className="text-[#5145FF]">POST /recovery/policy-lab/simulate</code>
            </p>

            {error ? <div className="mt-4"><ErrorState message={error} /></div> : null}

            {!result && !error ? (
              <div className="mt-8 flex flex-col items-center justify-center rounded-2xl border border-dashed border-[#D2D7F0] bg-[#F7F8FF] px-6 py-12 text-center">
                <ShieldCheck className="h-8 w-8 text-[#5145FF]" />
                <p className="mt-3 text-sm font-semibold text-[#171A2B]">
                  Configure scenario &amp; run evaluation
                </p>
                <p className="mt-1 text-xs text-[#767E9D]">
                  Try toggling Opt-Out, Bank Outage, Amount &gt; ₹10,000, or Hour 22:00 IST.
                </p>
              </div>
            ) : result ? (
              <motion.div
                key={JSON.stringify(result.evaluation)}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                className="mt-4 space-y-4"
              >
                <div
                  className={`flex items-center justify-between rounded-xl border p-4 ${
                    result.evaluation.allowed
                      ? "border-[#10B981]/35 bg-[#ECFDF5]"
                      : "border-[#F43F5E]/35 bg-[#FFF1F2]"
                  }`}
                >
                  <div className="flex items-center gap-2.5">
                    {result.evaluation.allowed ? (
                      <ShieldCheck className="h-5 w-5 text-[#10B981]" />
                    ) : (
                      <ShieldAlert className="h-5 w-5 text-[#F43F5E]" />
                    )}
                    <div>
                      <p className="text-sm font-bold text-[#171A2B]">
                        {result.evaluation.decision} → Final Action:{" "}
                        <span className="font-mono">{result.evaluation.final_action}</span>
                      </p>
                      <p className="text-xs text-[#4E5573]">{result.evaluation.primary_reason}</p>
                    </div>
                  </div>
                  <StatusBadge value={result.evaluation.decision} />
                </div>

                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {result.pipeline_trace.map((step) => (
                    <div
                      key={step.stage}
                      className="rounded-xl border border-[#E4E8FF] bg-[#F7F8FF] p-3"
                    >
                      <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#5145FF]">
                        {step.stage}
                      </p>
                      <p className="mt-1 text-xs font-medium text-[#171A2B]">{step.detail}</p>
                    </div>
                  ))}
                </div>

                {result.evaluation.rule_violations.length > 0 ? (
                  <div>
                    <p className="text-xs font-semibold text-[#BE123C]">Triggered Guardrails:</p>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {result.evaluation.rule_violations.map((r) => (
                        <StatusBadge key={r} value="denied" label={formatLabel(r)} />
                      ))}
                    </div>
                  </div>
                ) : null}
              </motion.div>
            ) : null}
          </div>
        </div>
      </div>

      {/* Live 8 Guardrails Grid */}
      {guardrails.length > 0 ? (
        <section className="space-y-3">
          <h2 className="text-base font-bold text-[#171A2B]">
            Active Canonical Guardrails (Live DB Trigger Counts)
          </h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {guardrails.map((g) => (
              <div key={g.rule} className="stitch-card p-4">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-bold text-[#171A2B]">{g.rule}</span>
                  <span className="rounded-full bg-[#EEF0FF] px-2.5 py-0.5 font-mono text-xs font-semibold text-[#5145FF]">
                    {g.triggered_count}
                  </span>
                </div>
                <p className="mt-1.5 text-xs text-[#4E5573]">{g.threshold}</p>
                <p className="mt-1 text-[11px] text-[#767E9D]">{g.prevents}</p>
              </div>
            ))}
          </div>
        </section>
      ) : null}
    </PageTransition>
  );
}
