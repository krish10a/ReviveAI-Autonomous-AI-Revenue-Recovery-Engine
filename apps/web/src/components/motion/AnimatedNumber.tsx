"use client";

import React, { useEffect, useRef, useState } from "react";
import { animate, useReducedMotion } from "motion/react";

interface AnimatedNumberProps {
  value: number | null | undefined;
  formatter: (v: number) => string;
  className?: string;
}

/**
 * Hardware-friendly count-up/tween that respects `prefers-reduced-motion`
 * and renders `—` immediately when value is null/undefined.
 */
export function AnimatedNumber({ value, formatter, className = "" }: AnimatedNumberProps) {
  const prefersReduced = useReducedMotion();
  const prevRef = useRef<number>(0);
  const [display, setDisplay] = useState<number>(value ?? 0);

  useEffect(() => {
    if (value === null || value === undefined || Number.isNaN(value) || prefersReduced) {
      return;
    }
    const start = prevRef.current;
    const controls = animate(start, value, {
      duration: 0.65,
      ease: [0.22, 1, 0.36, 1],
      onUpdate: (latest) => setDisplay(latest),
      onComplete: () => {
        prevRef.current = value;
        setDisplay(value);
      },
    });
    return () => controls.stop();
  }, [value, prefersReduced]);

  if (value === null || value === undefined || Number.isNaN(value)) {
    return <span className={`tabular-nums ${className}`}>—</span>;
  }

  const shown = prefersReduced ? value : display;
  return <span className={`tabular-nums ${className}`}>{formatter(shown)}</span>;
}
