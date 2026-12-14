import React from "react";
import { AlertTriangle, RotateCcw } from "lucide-react";

export function ErrorState({
  title = "Backend Request Failed",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-2xl border border-[#F43F5E]/35 bg-[#FFF1F2] p-5 text-[#171A2B]"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white text-[#F43F5E] shadow-xs">
            <AlertTriangle className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-[#9F1239]">{title}</h3>
            <p className="mt-0.5 text-sm text-[#881337]">{message}</p>
          </div>
        </div>
        {onRetry ? (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex shrink-0 items-center gap-2 rounded-xl border border-[#F43F5E]/30 bg-white px-4 py-2 text-xs font-semibold text-[#BE123C] shadow-xs transition hover:bg-[#FFF5F5]"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Retry
          </button>
        ) : null}
      </div>
    </div>
  );
}
