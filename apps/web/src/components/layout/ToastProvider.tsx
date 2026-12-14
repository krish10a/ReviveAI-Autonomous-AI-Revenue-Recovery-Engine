"use client";

import React, { createContext, useCallback, useContext, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { CheckCircle2, AlertTriangle, Info, X } from "lucide-react";

type ToastKind = "success" | "error" | "info";

interface ToastItem {
  id: string;
  title: string;
  description?: string;
  kind: ToastKind;
}

interface ToastContextValue {
  pushToast: (toast: Omit<ToastItem, "id">) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushToast = useCallback(
    (toast: Omit<ToastItem, "id">) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-3), { ...toast, id }]);
      setTimeout(() => dismiss(id), 4500);
    },
    [dismiss]
  );

  return (
    <ToastContext.Provider value={{ pushToast }}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0"
      >
        <AnimatePresence initial={false}>
          {toasts.map((t) => {
            const Icon =
              t.kind === "success"
                ? CheckCircle2
                : t.kind === "error"
                ? AlertTriangle
                : Info;
            const ring =
              t.kind === "success"
                ? "border-[#10B981]/30 bg-white text-[#171A2B]"
                : t.kind === "error"
                ? "border-[#F43F5E]/35 bg-white text-[#171A2B]"
                : "border-[#5145FF]/30 bg-white text-[#171A2B]";
            const iconColor =
              t.kind === "success"
                ? "text-[#10B981]"
                : t.kind === "error"
                ? "text-[#F43F5E]"
                : "text-[#5145FF]";

            return (
              <motion.div
                key={t.id}
                layout
                initial={{ opacity: 0, y: 16, scale: 0.96 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 10, scale: 0.96 }}
                transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
                className={`pointer-events-auto flex items-start gap-3 rounded-xl border p-3.5 shadow-lg ${ring}`}
              >
                <Icon className={`mt-0.5 h-5 w-5 shrink-0 ${iconColor}`} />
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold leading-tight">{t.title}</p>
                  {t.description ? (
                    <p className="mt-1 text-xs text-[#4E5573]">{t.description}</p>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={() => dismiss(t.id)}
                  aria-label="Dismiss notification"
                  className="rounded-md p-1 text-[#767E9D] transition hover:bg-[#EEF0FF] hover:text-[#171A2B]"
                >
                  <X className="h-4 w-4" />
                </button>
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast must be used within ToastProvider");
  }
  return ctx;
}
