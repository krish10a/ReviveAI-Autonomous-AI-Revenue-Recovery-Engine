"use client";

import React, { useState } from "react";
import { CheckCircle2, FolderOpen, IndianRupee, Percent } from "lucide-react";
import { useOverview } from "@/hooks/useOverview";
import { useToast } from "@/components/layout/ToastProvider";
import { PageTransition, StaggerGroup, StaggerItem } from "@/components/motion/PageTransition";
import { HeroBanner } from "@/components/overview/HeroBanner";
import { KpiCard } from "@/components/ui/KpiCard";
import { RevenueChart } from "@/components/overview/RevenueChart";
import { RecentDecisionsList } from "@/components/overview/RecentDecisionsList";
import { RecentCasesTable } from "@/components/overview/RecentCasesTable";
import { ErrorState } from "@/components/ui/ErrorState";
import { formatINR, formatNumber, formatPercent } from "@/lib/format";

export default function OverviewPage() {
  const [rangeDays, setRangeDays] = useState<number | null>(null);
  const { overview, feed, health, loading, simulating, error, reload, runSimulation } =
    useOverview(rangeDays);
  const { pushToast } = useToast();

  const handleSimulate = async () => {
    try {
      const res = await runSimulation(12);
      pushToast({
        kind: "success",
        title: "Synthetic Demo Batch Completed",
        description: `Processed ${res.cases_generated} cases through ML, Policy Barrier, and Independent Verification.`,
      });
    } catch {
      pushToast({
        kind: "error",
        title: "Simulation Failed",
        description: "Unable to run batch simulation against backend.",
      });
    }
  };

  return (
    <PageTransition className="space-y-6">
      <HeroBanner
        health={health}
        loading={loading}
        simulating={simulating}
        onRunSimulation={handleSimulate}
        onRefresh={reload}
      />

      {error ? (
        <ErrorState
          title="Live Analytics Unavailable"
          message={error}
          onRetry={reload}
        />
      ) : null}

      {/* Exact 4 Main KPI Cards */}
      <StaggerGroup className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StaggerItem>
          <KpiCard
            title="Failed Payments"
            value={overview?.total_failed_payment_value}
            formatter={(v) => formatINR(v)}
            subtitle={
              overview
                ? `${overview.total_cases} total cases · Eligible ${formatINR(overview.policy_actionable_value, 0)}`
                : undefined
            }
            icon={IndianRupee}
            accentColor="indigo"
            loading={loading}
          />
        </StaggerItem>

        <StaggerItem>
          <KpiCard
            title="Money Recovered"
            value={overview?.revenue_recovered}
            formatter={(v) => formatINR(v)}
            subtitle={
              overview
                ? `Net ${formatINR(overview.net_recovery)} (cost ${formatINR(overview.recovery_cost)})`
                : undefined
            }
            icon={CheckCircle2}
            accentColor="emerald"
            loading={loading}
          />
        </StaggerItem>

        <StaggerItem>
          <KpiCard
            title="Recovery Rate"
            value={overview?.overall_recovery_rate_percent}
            formatter={(v) => formatPercent(v, 1)}
            subtitle={
              overview
                ? `Eligible rate: ${formatPercent(overview.actionable_recovery_rate_percent, 1)}`
                : undefined
            }
            icon={Percent}
            accentColor="cyan"
            loading={loading}
          />
        </StaggerItem>

        <StaggerItem>
          <KpiCard
            title="Open Cases"
            value={overview?.active_cases}
            formatter={(v) => formatNumber(Math.round(v))}
            subtitle={
              overview
                ? `${overview.deferred_cases_status_count} waiting · ${overview.escalated_cases_status_count} escalated`
                : undefined
            }
            icon={FolderOpen}
            accentColor="violet"
            loading={loading}
          />
        </StaggerItem>
      </StaggerGroup>

      {/* Main Chart + Recent AI Decisions */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-8">
          <RevenueChart
            series={feed?.performance_series ?? []}
            recoveredTotal={overview?.revenue_recovered ?? 0}
            unrecoveredTotal={overview?.remaining_unrecovered_value ?? 0}
            rangeDays={rangeDays}
            onRangeChange={setRangeDays}
            loading={loading}
          />
        </div>
        <div className="lg:col-span-4">
          <RecentDecisionsList
            decisions={feed?.recent_decisions ?? []}
            loading={loading}
          />
        </div>
      </div>

      {/* Recent Recovery Cases Table */}
      <RecentCasesTable
        cases={feed?.recent_cases ?? []}
        loading={loading}
        onRunSimulation={handleSimulate}
      />
    </PageTransition>
  );
}
