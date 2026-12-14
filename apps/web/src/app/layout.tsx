import type { Metadata } from "next";
import { Space_Grotesk, Plus_Jakarta_Sans, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { MotionProvider } from "@/components/motion/MotionProvider";
import { ToastProvider } from "@/components/layout/ToastProvider";
import { TopNav } from "@/components/layout/TopNav";
import { PageShell } from "@/components/layout/PageShell";

const spaceGrotesk = Space_Grotesk({
  subsets: ["latin"],
  weight: ["500", "600", "700"],
  variable: "--font-display",
  display: "swap",
});

const plusJakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "ReviveAI — Policy-Governed Revenue Recovery Engine",
  description:
    "AI-assisted, policy-governed revenue recovery platform with calibrated ML predictions, deterministic guardrails, and independent verification.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${spaceGrotesk.variable} ${plusJakarta.variable} ${jetbrainsMono.variable}`}
    >
      <body className="min-h-screen bg-transparent text-[#171A2B] antialiased">
        <MotionProvider>
          <ToastProvider>
            <TopNav />
            <PageShell>{children}</PageShell>
          </ToastProvider>
        </MotionProvider>
      </body>
    </html>
  );
}
