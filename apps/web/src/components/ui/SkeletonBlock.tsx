import React from "react";

export function SkeletonBlock({ className = "h-24 w-full" }: { className?: string }) {
  return <div className={`animate-pulse rounded-2xl bg-[#E4E8FF]/80 ${className}`} />;
}
