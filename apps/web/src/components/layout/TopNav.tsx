"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "motion/react";
import {
  Activity,
  FlaskConical,
  LayoutDashboard,
  ListChecks,
  Menu,
  ShieldCheck,
  X,
} from "lucide-react";
import { analyticsApi } from "@/lib/api/analytics";
import { healthApi } from "@/lib/api/health";
import type { SystemHealthResponse } from "@/lib/api/types";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/cases", label: "Recovery Cases", icon: ListChecks, showBadge: true },
  { href: "/policy-lab", label: "Policy Lab", icon: ShieldCheck },
  { href: "/experiments", label: "Experiments", icon: FlaskConical },
];

export function TopNav() {
  const pathname = usePathname();
  const [openCasesCount, setOpenCasesCount] = useState<number | null>(null);
  const [health, setHealth] = useState<SystemHealthResponse | null>(null);
  const [healthError, setHealthError] = useState(false);
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const controller = new AbortController();

    analyticsApi
      .getOverview(controller.signal)
      .then((res) => setOpenCasesCount(res.active_cases))
      .catch(() => {
        // Leave null if backend unavailable; never fabricate count
      });

    healthApi
      .getSystem(controller.signal)
      .then((res) => {
        setHealth(res);
        setHealthError(false);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setHealthError(true);
      });

    return () => controller.abort();
  }, [pathname]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (mobileOpen && !dialog.open) {
      dialog.showModal();
    } else if (!mobileOpen && dialog.open) {
      dialog.close();
    }
  }, [mobileOpen]);

  const isRouteActive = (href: string) => {
    if (href === "/") return pathname === "/";
    return pathname === href || pathname.startsWith(`${href}/`);
  };

  const healthBadge = healthError
    ? { label: "API Offline", dot: "bg-[#F43F5E]", cls: "border-[#F43F5E]/30 bg-[#FFF1F2] text-[#BE123C]" }
    : health
    ? {
        label: health.status === "healthy" ? "System Healthy" : "System Degraded",
        dot: health.status === "healthy" ? "bg-[#10B981]" : "bg-[#F59E0B]",
        cls:
          health.status === "healthy"
            ? "border-[#10B981]/30 bg-[#ECFDF5] text-[#047857]"
            : "border-[#F59E0B]/35 bg-[#FFFBEB] text-[#B45309]",
      }
    : { label: "Checking...", dot: "bg-[#8B5CF6]", cls: "border-[#D2D7F0] bg-[#EEF0FF] text-[#4E5573]" };

  return (
    <header className="sticky top-0 z-40 border-b border-[#D2D7F0] bg-white/85 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-[1440px] items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        {/* Brand Lockup */}
        <Link href="/" className="flex items-center gap-2.5 shrink-0">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#5145FF] to-[#06B6D4] text-white shadow-sm">
            <Activity className="h-5 w-5" />
          </div>
          <div className="flex flex-col">
            <span className="text-base font-bold tracking-tight text-[#171A2B]">
              ReviveAI
            </span>
            <span className="text-[10px] font-medium uppercase tracking-wider text-[#767E9D]">
              Smart Payment Recovery
            </span>
          </div>
        </Link>

        {/* Centered Pill Navigation (Desktop) */}
        <nav
          aria-label="Primary navigation"
          className="hidden items-center gap-1 rounded-full border border-[#D2D7F0] bg-[#EEF0FF]/70 p-1 lg:flex"
        >
          {NAV_ITEMS.map((item) => {
            const active = isRouteActive(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`relative flex items-center gap-2 rounded-full px-4 py-1.5 text-sm font-medium transition-colors ${
                  active ? "text-white" : "text-[#4E5573] hover:text-[#171A2B]"
                }`}
              >
                {active ? (
                  <motion.span
                    layoutId="activeNavPill"
                    transition={{ type: "spring", stiffness: 420, damping: 32 }}
                    className="absolute inset-0 rounded-full bg-[#5145FF] shadow-sm"
                  />
                ) : null}
                <Icon className="relative z-10 h-4 w-4" />
                <span className="relative z-10">{item.label}</span>
                {item.showBadge && openCasesCount !== null ? (
                  <span
                    className={`relative z-10 rounded-full px-2 py-0.5 font-mono text-[11px] font-semibold ${
                      active
                        ? "bg-white/20 text-white"
                        : "bg-white text-[#5145FF] border border-[#D2D7F0]"
                    }`}
                  >
                    {openCasesCount}
                  </span>
                ) : null}
              </Link>
            );
          })}
        </nav>

        {/* Right Live Status Indicators */}
        <div className="flex items-center gap-2.5 shrink-0">
          <span
            className={`hidden md:inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${healthBadge.cls}`}
          >
            <span className={`h-2 w-2 rounded-full ${healthBadge.dot}`} />
            {healthBadge.label}
          </span>

          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation menu"
            className="inline-flex items-center justify-center rounded-xl border border-[#D2D7F0] bg-white p-2 text-[#171A2B] transition hover:bg-[#EEF0FF] lg:hidden"
          >
            <Menu className="h-5 w-5" />
          </button>
        </div>
      </div>

      {/* Responsive Mobile Navigation Drawer */}
      <dialog
        ref={dialogRef}
        onClose={() => setMobileOpen(false)}
        className="m-0 ml-auto h-full max-h-full w-72 max-w-[85vw] border-l border-[#D2D7F0] bg-white p-5 shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-[#D2D7F0] pb-4">
          <span className="text-base font-bold text-[#171A2B]">ReviveAI</span>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation menu"
            className="rounded-lg p-1.5 text-[#4E5573] hover:bg-[#EEF0FF]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="mt-4 flex flex-col gap-1.5">
          {NAV_ITEMS.map((item) => {
            const active = isRouteActive(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`flex items-center justify-between rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                  active
                    ? "bg-[#5145FF] text-white"
                    : "text-[#4E5573] hover:bg-[#EEF0FF] hover:text-[#171A2B]"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4" />
                  {item.label}
                </span>
                {item.showBadge && openCasesCount !== null ? (
                  <span
                    className={`rounded-full px-2 py-0.5 font-mono text-xs ${
                      active ? "bg-white/20 text-white" : "bg-[#EEF0FF] text-[#5145FF]"
                    }`}
                  >
                    {openCasesCount}
                  </span>
                ) : null}
              </Link>
            );
          })}
        </nav>

        <div className="mt-6 space-y-2 border-t border-[#D2D7F0] pt-4">
          <div className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium ${healthBadge.cls}`}>
            <span className={`h-2 w-2 rounded-full ${healthBadge.dot}`} />
            {healthBadge.label}
          </div>
          <p className="font-mono text-[11px] text-[#767E9D]">
            Mode: {health?.executor.execution_mode ?? "simulation"} ·{" "}
            {health?.database.engine ?? "DB"}
          </p>
        </div>
      </dialog>
    </header>
  );
}
