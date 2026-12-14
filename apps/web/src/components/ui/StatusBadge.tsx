import React from "react";
import { formatLabel } from "@/lib/format";

const STYLES: Record<string, string> = {
  recovered: "border-[#10B981]/30 bg-[#ECFDF5] text-[#047857]",
  verified: "border-[#10B981]/30 bg-[#ECFDF5] text-[#047857]",
  allowed: "border-[#10B981]/30 bg-[#ECFDF5] text-[#047857]",
  healthy: "border-[#10B981]/30 bg-[#ECFDF5] text-[#047857]",
  trained_ml: "border-[#5145FF]/30 bg-[#EEF0FF] text-[#5145FF]",
  open: "border-[#06B6D4]/35 bg-[#ECFEFF] text-[#0E7490]",
  pending: "border-[#06B6D4]/35 bg-[#ECFEFF] text-[#0E7490]",
  executed: "border-[#5145FF]/30 bg-[#EEF0FF] text-[#5145FF]",
  approved: "border-[#5145FF]/30 bg-[#EEF0FF] text-[#5145FF]",
  deferred: "border-[#F59E0B]/35 bg-[#FFFBEB] text-[#B45309]",
  wait: "border-[#F59E0B]/35 bg-[#FFFBEB] text-[#B45309]",
  escalated: "border-[#8B5CF6]/35 bg-[#F5F3FF] text-[#6D28D9]",
  escalate: "border-[#8B5CF6]/35 bg-[#F5F3FF] text-[#6D28D9]",
  fallback_heuristic: "border-[#F59E0B]/35 bg-[#FFFBEB] text-[#B45309]",
  stopped: "border-[#F43F5E]/30 bg-[#FFF1F2] text-[#BE123C]",
  stop: "border-[#F43F5E]/30 bg-[#FFF1F2] text-[#BE123C]",
  denied: "border-[#F43F5E]/30 bg-[#FFF1F2] text-[#BE123C]",
  failed: "border-[#F43F5E]/30 bg-[#FFF1F2] text-[#BE123C]",
  expired: "border-[#767E9D]/30 bg-[#EEF0FF] text-[#4E5573]",
  none: "border-[#D2D7F0] bg-[#F7F8FF] text-[#767E9D]",
};

export function StatusBadge({
  value,
  label,
  className = "",
}: {
  value: string | null | undefined;
  label?: string;
  className?: string;
}) {
  const key = (value || "none").toLowerCase();
  const style = STYLES[key] || "border-[#D2D7F0] bg-[#EEF0FF] text-[#4E5573]";
  const text = label || (value ? formatLabel(value) : "—");

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-semibold uppercase tracking-wide ${style} ${className}`}
    >
      {text}
    </span>
  );
}
