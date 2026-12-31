import type { Metadata } from "next";
import { Suspense } from "react";
import "./fonts.css";
import "./globals.css";

import { ShellSwitch } from "@/components/layout/ShellSwitch";

export const metadata: Metadata = {
  title: { default: "Truestead", template: "%s · Truestead" },
  description: "One true book for your household's money.",
  authors: [{ name: "Diljot Singh" }],
};

// Applies the saved theme before first paint so there is no flash (specs/022 FR-010).
const THEME_SCRIPT = `try{var d=document.documentElement,t=localStorage.getItem("ts-theme"),s=localStorage.getItem("ts-density");if(t==="light"||t==="dark")d.dataset.theme=t;if(s==="compact")d.dataset.density=s}catch(e){}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      {/* browser extensions (password managers, spell checkers) add attributes to <body> before React loads */}
      <body className="antialiased" suppressHydrationWarning>
        {/* the current path is only known per request, so the shell streams in after prerendering */}
        <Suspense fallback={null}>
          <ShellSwitch>{children}</ShellSwitch>
        </Suspense>
      </body>
    </html>
  );
}
