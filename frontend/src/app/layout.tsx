import type { Metadata } from "next";
import { Suspense } from "react";
import "./fonts.css";
import "./globals.css";

import { ShellGate } from "@/components/layout/ShellGate";

export const metadata: Metadata = {
  title: { default: "Truestead", template: "%s · Truestead" },
  description: "One true book for your household's money.",
  authors: [{ name: "Diljot Singh" }],
};

// Applies the saved theme before first paint so there is no flash (specs/022 FR-010).
const THEME_SCRIPT = `try{var t=localStorage.getItem("ts-theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="antialiased">
        {/* the current path is only known per request, so the shell streams in after prerendering */}
        <Suspense fallback={null}>
          <ShellGate>{children}</ShellGate>
        </Suspense>
      </body>
    </html>
  );
}
