"use client";

import React from "react";
import { useParams } from "next/navigation";
import { useCaseDetail } from "@/hooks/useCaseDetail";
import { useToast } from "@/components/layout/ToastProvider";
import { PageTransition } from "@/components/motion/PageTransition";
import { CaseHeaderCard } from "@/components/cases/CaseHeaderCard";
import { CaseDiagnosticsPanel } from "@/components/cases/CaseDiagnosticsPanel";
import { PolicyExecutionPanel } from "@/components/cases/PolicyExecutionPanel";
import { AuditTimeline } from "@/components/cases/AuditTimeline";
import { ErrorState } from "@/components/ui/ErrorState";
import { SkeletonBlock } from "@/components/ui/SkeletonBlock";
import { ApiError } from "@/lib/api/client";

export default function CaseDetailPage() {
  const params = useParams<{ id: string }>();
  const caseId = Number(params?.id);
  const { detail, loading, mutating, error, reload, runAction } = useCaseDetail(caseId);
  const { pushToast } = useToast();

  const handleAction = async (action: "evaluate" | "execute" | "escalate" | "stop") => {
    try {
      const updated = await runAction(action);
      pushToast({
        kind: "success",
        title: `Case #${caseId} ${action} completed`,
        description: `Current status: ${(updated.case.status || "updated").toUpperCase()}`,
      });
    } catch (err) {
      pushToast({
        kind: "error",
        title: `Failed to ${action} case`,
        description: err instanceof ApiError ? err.detail : "Unexpected backend error.",
      });
    }
  };

  if (loading) {
    return (
      <div className="space-y-6">
        <SkeletonBlock className="h-44 w-full" />
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <SkeletonBlock className="h-80 lg:col-span-7" />
          <SkeletonBlock className="h-80 lg:col-span-5" />
        </div>
      </div>
    );
  }

  if (error || !detail) {
    return (
      <ErrorState
        title="Unable to Load Recovery Case"
        message={error || "Recovery case not found."}
        onRetry={reload}
      />
    );
  }

  return (
    <PageTransition className="space-y-6">
      <CaseHeaderCard detail={detail} mutating={mutating} onAction={handleAction} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-7">
          <CaseDiagnosticsPanel detail={detail} />
        </div>
        <div className="lg:col-span-5">
          <PolicyExecutionPanel detail={detail} />
        </div>
      </div>

      <AuditTimeline events={detail.timeline} />
    </PageTransition>
  );
}
