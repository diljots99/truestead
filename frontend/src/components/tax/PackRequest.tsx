"use client";

import { BUTTON_PRIMARY } from "@/components/ui/field";
import { useSend } from "@/lib/useSend";

/** Asks for the Excel and PDF summary for your chartered accountant. PAN is masked. */
export function PackRequest({ person, year }: { person: string; year: number }) {
  const { send, problem } = useSend();
  return (
    <div className="space-y-2">
      <p className="max-w-reading text-fg-secondary">
        Makes an Excel file and a PDF with the figures, the sections and the flags. The PAN is masked. You may
        be asked to sign in again first.
      </p>
      <button
        type="button"
        className={BUTTON_PRIMARY}
        onClick={() => send("POST", `/tax/people/${person}/packs`, { financial_year: year })}
      >
        Make the pack
      </button>
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}
    </div>
  );
}
