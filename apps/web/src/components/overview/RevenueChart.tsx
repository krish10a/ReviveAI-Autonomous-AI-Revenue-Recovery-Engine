"use client";

import React, { useMemo, useState } from "react";
import { motion } from "motion/react";
import { BarChart3 } from "lucide-react";
import { formatINR } from "@/lib/format";
import type { PerformancePoint } from "@/lib/api/types";

interface RevenueChartProps {
  series: PerformancePoint[];
  recoveredTotal: number;
  unrecoveredTotal: number;
  rangeDays: number | null;
  onRangeChange: (days: number | null) => void;
  loading: boolean;
}

const RANGES: Array<{ label: string; value: number | null }> = [
  { label: "All", value: null },
  { label: "7D", value: 7 },
  { label: "30D", value: 30 },
  { label: "90D", value: 90 },
];

export function RevenueChart({
  series,
  recoveredTotal,
  unrecoveredTotal,
  rangeDays,
  onRangeChange,
  loading,
}: RevenueChartProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const chart = useMemo(() => {
    if (!series.length) return null;
    const width = 680;
    const height = 220;
    const padX = 28;
    const padY = 20;
    const usableW = width - padX * 2;
    const usableH = height - padY * 2;
    const maxVal = Math.max(
      1,
      ...series.map((p) => Math.max(p.failed_value, p.recovered_value))
    );

    const coords = series.map((p, idx) => {
      const x =
        series.length === 1
          ? width / 2
          : padX + (idx / (series.length - 1)) * usableW;
      const yFailed = padY + usableH - (p.failed_value / maxVal) * usableH;
      const yRec = padY + usableH - (p.recovered_value / maxVal) * usableH;
      return { x, yFailed, yRec, point: p };
    });

    const buildLine = (key: "yFailed" | "yRec") =>
      coords.map((c, i) => `${i === 0 ? "M" : "L"} ${c.x.toFixed(1)} ${c[key].toFixed(1)}`).join(" ");

    const areaRec =
      coords.length > 0
        ? `${buildLine("yRec")} L ${coords[coords.length - 1].x.toFixed(1)} ${(height - padY).toFixed(1)} L ${coords[0].x.toFixed(1)} ${(height - padY).toFixed(1)} Z`
        : "";

    return {
      width,
      height,
      padY,
      coords,
      lineFailed: buildLine("yFailed"),
      lineRec: buildLine("yRec"),
      areaRec,
    };
  }, [series]);

  const totalCombined = recoveredTotal + unrecoveredTotal;
  const recoveredShare = totalCombined > 0 ? (recoveredTotal / totalCombined) * 100 : 0;
  const activePoint = hoverIdx !== null && chart?.coords[hoverIdx] ? chart.coords[hoverIdx] : null;

  return (
    <div className="stitch-card flex flex-col justify-between p-5 sm:p-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-base font-bold text-[#171A2B]">Revenue Performance</h2>
          <p className="text-xs text-[#4E5573]">
            Live DB daily failed payment value vs verified recovered revenue
          </p>
        </div>

        <div className="inline-flex items-center gap-1 rounded-full border border-[#D2D7F0] bg-[#EEF0FF]/70 p-1 self-start">
          {RANGES.map((r) => {
            const active = rangeDays === r.value;
            return (
              <button
                key={r.label}
                type="button"
                onClick={() => onRangeChange(r.value)}
                className={`relative rounded-full px-3 py-1 text-xs font-semibold transition-colors ${
                  active ? "text-white" : "text-[#4E5573] hover:text-[#171A2B]"
                }`}
              >
                {active ? (
                  <motion.span
                    layoutId="chartRangePill"
                    transition={{ type: "spring", stiffness: 420, damping: 32 }}
                    className="absolute inset-0 rounded-full bg-[#5145FF]"
                  />
                ) : null}
                <span className="relative z-10">{r.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* SVG Interactive Chart */}
      <div className="relative mt-5 min-h-[230px]">
        {loading ? (
          <div className="h-[220px] w-full animate-pulse rounded-xl bg-[#EEF0FF]" />
        ) : !chart ? (
          <div className="flex h-[220px] flex-col items-center justify-center rounded-xl border border-dashed border-[#D2D7F0] bg-[#F7F8FF] text-center">
            <BarChart3 className="h-7 w-7 text-[#767E9D]" />
            <p className="mt-2 text-sm font-medium text-[#4E5573]">No revenue series in selected window</p>
            <p className="text-xs text-[#767E9D]">Run Demo Simulation to populate live cases.</p>
          </div>
        ) : series.length === 1 ? (
          <div className="flex h-[220px] flex-col justify-center gap-5 rounded-xl border border-[#E4E8FF] bg-[#F7F8FF]/60 p-5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-[#171A2B]">
                {series[0].label} ({series[0].cases_count} cases)
              </span>
              <span className="font-mono text-[#767E9D]">Single-Day Snapshot</span>
            </div>

            <div className="space-y-3">
              <div>
                <div className="flex justify-between text-xs font-medium">
                  <span className="text-[#4E5573]">Failed Payments</span>
                  <span className="font-mono font-bold text-[#5145FF]">
                    {formatINR(series[0].failed_value)}
                  </span>
                </div>
                <div className="mt-1.5 h-4 w-full overflow-hidden rounded-full bg-[#E4E8FF]">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: "100%" }}
                    transition={{ duration: 0.65, ease: [0.22, 1, 0.36, 1] }}
                    className="h-full rounded-full bg-gradient-to-r from-[#5145FF] to-[#8B5CF6]"
                  />
                </div>
              </div>

              <div>
                <div className="flex justify-between text-xs font-medium">
                  <span className="text-[#4E5573]">Money Recovered</span>
                  <span className="font-mono font-bold text-[#047857]">
                    {formatINR(series[0].recovered_value)}
                  </span>
                </div>
                <div className="mt-1.5 h-4 w-full overflow-hidden rounded-full bg-[#E4E8FF]">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{
                      width: `${
                        series[0].failed_value > 0
                          ? Math.min(100, (series[0].recovered_value / series[0].failed_value) * 100)
                          : 0
                      }%`,
                    }}
                    transition={{ duration: 0.75, ease: [0.22, 1, 0.36, 1] }}
                    className="h-full rounded-full bg-gradient-to-r from-[#10B981] to-[#06B6D4]"
                  />
                </div>
              </div>
            </div>
          </div>
        ) : (
          <div className="relative">
            <svg
              viewBox={`0 0 ${chart.width} ${chart.height}`}
              className="h-[220px] w-full overflow-visible"
              role="img"
              aria-label="Revenue recovery performance chart"
            >
              <defs>
                <linearGradient id="recFill" x1="0" x2="0" y1="0" y2="1">
                  <stop offset="0%" stopColor="#10B981" stopOpacity="0.28" />
                  <stop offset="100%" stopColor="#10B981" stopOpacity="0.02" />
                </linearGradient>
              </defs>

              {[0.25, 0.5, 0.75, 1].map((frac) => {
                const y = chart.padY + (chart.height - chart.padY * 2) * frac;
                return (
                  <line
                    key={frac}
                    x1={28}
                    x2={chart.width - 28}
                    y1={y}
                    y2={y}
                    stroke="#E4E8FF"
                    strokeDasharray="4 4"
                  />
                );
              })}

              {chart.coords.length > 1 ? (
                <>
                  <path d={chart.areaRec} fill="url(#recFill)" />
                  <motion.path
                    d={chart.lineFailed}
                    fill="none"
                    stroke="#5145FF"
                    strokeWidth="2.5"
                    strokeLinecap="round"
                    initial={{ pathLength: 0 }}
                    animate={{ pathLength: 1 }}
                    transition={{ duration: 0.75, ease: [0.22, 1, 0.36, 1] }}
                  />
                  <motion.path
                    d={chart.lineRec}
                    fill="none"
                    stroke="#10B981"
                    strokeWidth="2.75"
                    strokeLinecap="round"
                    initial={{ pathLength: 0 }}
                    animate={{ pathLength: 1 }}
                    transition={{ duration: 0.85, ease: [0.22, 1, 0.36, 1] }}
                  />
                </>
              ) : null}

              {chart.coords.map((c, idx) => (
                <g key={c.point.date}>
                  <circle
                    cx={c.x}
                    cy={c.yFailed}
                    r={hoverIdx === idx ? 5.5 : 3.5}
                    fill="#5145FF"
                    stroke="#FFFFFF"
                    strokeWidth="2"
                  />
                  <circle
                    cx={c.x}
                    cy={c.yRec}
                    r={hoverIdx === idx ? 5.5 : 3.5}
                    fill="#10B981"
                    stroke="#FFFFFF"
                    strokeWidth="2"
                  />
                  <rect
                    x={c.x - 18}
                    y={0}
                    width={36}
                    height={chart.height}
                    fill="transparent"
                    className="cursor-pointer"
                    onMouseEnter={() => setHoverIdx(idx)}
                    onMouseLeave={() => setHoverIdx(null)}
                  />
                </g>
              ))}
            </svg>

            {activePoint ? (
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#D2D7F0] bg-[#F7F8FF] px-3.5 py-2 text-xs">
                <span className="font-mono font-semibold text-[#171A2B]">
                  {activePoint.point.label} ({activePoint.point.cases_count} cases)
                </span>
                <div className="flex flex-wrap items-center gap-4 font-mono">
                  <span className="text-[#5145FF]">
                    Failed: {formatINR(activePoint.point.failed_value)}
                  </span>
                  <span className="text-[#047857]">
                    Recovered: {formatINR(activePoint.point.recovered_value)}
                  </span>
                </div>
              </div>
            ) : (
              <div className="mt-2 flex items-center justify-between text-xs text-[#767E9D]">
                <div className="flex items-center gap-4">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#5145FF]" />
                    Failed Value
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#10B981]" />
                    Verified Recovered
                  </span>
                </div>
                <span className="font-mono">Hover points for daily breakdown</span>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Recovered vs Unrecovered Bar */}
      <div className="mt-5 border-t border-[#E4E8FF] pt-4">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="font-medium text-[#4E5573]">
            Verified Recovered: <strong className="font-mono text-[#047857]">{formatINR(recoveredTotal)}</strong>
          </span>
          <span className="font-medium text-[#4E5573]">
            Unrecovered: <strong className="font-mono text-[#171A2B]">{formatINR(unrecoveredTotal)}</strong>
          </span>
        </div>
        <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-[#EEF0FF]">
          <motion.div
            initial={{ width: 0 }}
            animate={{ width: `${Math.min(100, Math.max(0, recoveredShare))}%` }}
            transition={{ duration: 0.65, ease: [0.22, 1, 0.36, 1] }}
            className="h-full rounded-full bg-gradient-to-r from-[#10B981] to-[#06B6D4]"
          />
        </div>
      </div>
    </div>
  );
}
