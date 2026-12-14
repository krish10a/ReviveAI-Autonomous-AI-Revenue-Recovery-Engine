"use client";

import React, { useEffect, useRef } from "react";
import { AlertTriangle } from "lucide-react";

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel: string;
  tone?: "danger" | "primary";
  loading?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel,
  tone = "danger",
  loading = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const ref = useRef<HTMLDialogElement | null>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  return (
    <dialog
      ref={ref}
      onClose={onCancel}
      className="m-auto w-full max-w-md rounded-2xl border border-[#D2D7F0] bg-white p-6 shadow-2xl"
    >
      <div className="flex items-start gap-3">
        <div
          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${
            tone === "danger"
              ? "bg-[#FFF1F2] text-[#F43F5E]"
              : "bg-[#EEF0FF] text-[#5145FF]"
          }`}
        >
          <AlertTriangle className="h-5 w-5" />
        </div>
        <div>
          <h3 className="text-base font-bold text-[#171A2B]">{title}</h3>
          <p className="mt-1.5 text-sm text-[#4E5573]">{description}</p>
        </div>
      </div>

      <div className="mt-6 flex items-center justify-end gap-2.5">
        <button
          type="button"
          onClick={onCancel}
          disabled={loading}
          className="rounded-xl border border-[#D2D7F0] bg-white px-4 py-2 text-sm font-medium text-[#4E5573] transition hover:bg-[#EEF0FF]"
        >
          Cancel
        </button>
        <button
          type="button"
          onClick={onConfirm}
          disabled={loading}
          className={`rounded-xl px-4 py-2 text-sm font-semibold text-white transition disabled:opacity-60 ${
            tone === "danger"
              ? "bg-[#F43F5E] hover:bg-[#E11D48]"
              : "bg-[#5145FF] hover:bg-[#4236EB]"
          }`}
        >
          {loading ? "Processing..." : confirmLabel}
        </button>
      </div>
    </dialog>
  );
}
