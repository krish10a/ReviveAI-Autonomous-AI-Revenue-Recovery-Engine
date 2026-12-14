"use client";

import React from "react";
import { motion } from "motion/react";
import type { LucideIcon } from "lucide-react";
import { AnimatedNumber } from "@/components/motion/AnimatedNumber";

interface KpiCardProps {
  title: string;
  value: number | null | undefined;
  formatter: (v: number) => string;
  subtitle?: string;
  icon: LucideIcon;
  accentColor?: "indigo" | "emerald" | "cyan" | "violet";
  loading?: boolean;
}

const ACCENT = {
  indigo: {
    iconBg: "bg-[#EEF0FF] text-[#5145FF]",
    bar: "from-[#5145FF] to-[#8B5CF6]",
  },
  emerald: {
    iconBg: "bg-[#ECFDF5] text-[#10B981]",
    bar: "from-[#10B981] to-[#06B6D4]",
  },
  cyan: {
    iconBg: "bg-[#ECFEFF] text-[#06B6D4]",
    bar: "from-[#06B6D4] to-[#5145FF]",
  },
  violet: {
    iconBg: "bg-[#F5F3FF] text-[#8B5CF6]",
    bar: "from-[#8B5CF6] to-[#5145FF]",
  },
};

export function KpiCard({
  title,
  value,
  formatter,
  subtitle,
  icon: Icon,
  accentColor = "indigo",
  loading = false,
}: KpiCardProps) {
  const theme = ACCENT[accentColor];

  return (
    <motion.div
      whileHover={{ y: -2 }}
      transition={{ duration: 0.16, ease: [0.22, 1, 0.36, 1] }}
      className="stitch-card stitch-card-hover relative overflow-hidden p-5"
    >
      <div className={`absolute inset-x-0 top-0 h-1 bg-gradient-to-r ${theme.bar}`} />
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wider text-[#767E9D]">
            {title}
          </p>
          {loading ? (
            <div className="mt-2.5 h-8 w-32 animate-pulse rounded-lg bg-[#EEF0FF]" />
          ) : (
            <div className="mt-2 text-2xl font-bold tracking-tight text-[#171A2B] sm:text-[1.65rem]">
              <AnimatedNumber value={value} formatter={formatter} />
            </div>
          )}
          {loading ? (
            <div className="mt-2 h-3.5 w-24 animate-pulse rounded bg-[#EEF0FF]" />
          ) : subtitle ? (
            <p className="mt-1.5 truncate text-xs text-[#4E5573]">{subtitle}</p>
          ) : null}
        </div>
        <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${theme.iconBg}`}>
          <Icon className="h-5 w-5" />
        </div>
      </div>
    </motion.div>
  );
}
