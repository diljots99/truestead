"use client";

import { BUTTON_SECONDARY } from "@/components/ui/field";

/** A copy of the page through the browser's own print, which can also save a PDF. */
export function PrintButton() {
  return (
    <button type="button" className={BUTTON_SECONDARY} onClick={() => window.print()}>
      Print or save as PDF
    </button>
  );
}
