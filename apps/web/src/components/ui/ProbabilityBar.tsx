"use client";

import React from "react";
import { motion } from "motion/react";

export function ProbabilityBar({
  probability,
  label,
  eligible = true,
}: {
  probability: number;
  label?: string;
  eligible?: boolean;
}) {
  const clamped = Math.max(0, Math.min(1, probability));
  const pct = Math.round(clamped * 100);
  const fillClass = !eligible
    ? "bg-[#9CA3AF]"
    : pct >= 60
    ? "bg-gradient-to-r from-[#10B981] to-[#06B6D4]"
    : pct >= 35
    ? "bg-gradient-to-r from-[#5145FF] to-[#8B5CF6]"
    : "bg-gradient-to-r from-[#F59E0B] to-[#F43F5E]";

  return (
    <div className="space-y-1.5">
      {label ? (
        <div className="flex items-center justify-between text-xs">
          <span className="font-medium text-[#171A2B]">{label}</span>
          <span className="font-mono font-semibold text-[#171A2B] tabular-nums">
            {pct}%
          </span>
        </div>
      ) : null}
      <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#EEF0FF]">
        <motion.div
          initial={{ width: 0 }}
          animate={{ width: `${pct}%` }}
          transition={{ duration: 0.65, ease: [0.22, 1, 0.36, 1] }}
          className={`h-full rounded-full ${fillClass}`}
        />
      </div>
    </div>
  );
}
