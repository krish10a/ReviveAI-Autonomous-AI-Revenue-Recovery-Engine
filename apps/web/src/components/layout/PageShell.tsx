import React from "react";
import { ShaderMeshBackdrop } from "@/components/motion/ShaderMeshBackdrop";

export function PageShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative min-h-[calc(100vh-4rem)] flex flex-col">
      <ShaderMeshBackdrop variant="page" className="fixed inset-0 z-0" />
      <main className="relative z-10 mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
        {children}
      </main>
      <footer className="relative z-10 border-t border-[#D2D7F0] bg-white/75 backdrop-blur-xs">
        <div className="mx-auto flex max-w-[1440px] flex-col gap-1 px-4 py-4 text-xs text-[#767E9D] sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
          <span>
            ReviveAI — Smart Payment Recovery with Safety Rules
          </span>
          <span className="font-mono">
            Demo Environment · No Real Money
          </span>
        </div>
      </footer>
    </div>
  );
}
