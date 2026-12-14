/**
 * Consistent formatting utilities for ReviveAI (en-IN INR, IST timestamps, null-safe ratios).
 */

export function formatINR(amount: number | null | undefined, maximumFractionDigits = 2): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) {
    return "—";
  }
  const maxDigits = Math.max(0, Math.min(20, maximumFractionDigits));
  const minDigits = Math.min(maxDigits, amount % 1 === 0 ? 0 : 2);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: minDigits,
    maximumFractionDigits: maxDigits,
  }).format(amount);
}

export function formatPercent(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return `${value.toFixed(decimals)}%`;
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return new Intl.NumberFormat("en-IN").format(value);
}

export function formatTimestampIST(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(d) + " IST";
}

export function formatLabel(raw: string | null | undefined): string {
  if (!raw) return "—";
  return raw
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}
