/** Plain-language wording for an entry's audit history (FR-011). */
export interface AuditRow {
  sequence?: number;
  actor?: string;
  action?: string;
  after?: Record<string, unknown> | null;
  recorded_at?: string;
}

export function describe(row: AuditRow, categoryName: (id: string) => string | undefined): string {
  const after = row.after ?? {};
  const reason = typeof after.reason === "string" && after.reason ? `: ${after.reason}` : "";
  switch (row.action) {
    case "create_draft":
      return "Saved as a draft";
    case "edit_draft":
      return "Edited the draft";
    case "post":
      return "Recorded";
    case "tag": {
      const name = categoryName(String(after.category ?? "")) ?? "a category";
      return Number(after.version) > 1 ? `Changed the category to ${name}` : `Set the category to ${name}`;
    }
    case "correct":
      return `Corrected it${reason}`;
    case "reverse":
      return `Reversed it${reason}`;
    case "reclassify":
      return `Moved the amount to another account${reason}`;
    case "link_counterpart":
      return "Linked the two sides of this transfer";
    case "create_link":
      return "Linked it to the entry it replaces";
    default:
      return (row.action ?? "Changed").replaceAll("_", " ");
  }
}

/** "30 Nov 2026, 12:30" in the household's time zone. */
export function displayMoment(iso: string, timeZone = "Asia/Kolkata"): string {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone,
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(new Date(iso));
}

const LINK_LABELS: Record<string, string> = {
  reverses: "Reverses",
  reversed_by: "Reversed by",
  replaces: "Replaces",
  replaces_by: "Replaced by",
  reclassifies: "Moves an amount from",
  reclassifies_by: "Amount moved by",
  transfer_counterpart: "Other side of this transfer",
  transfer_counterpart_by: "Other side of this transfer",
};

export function linkLabel(type: string | undefined): string {
  return LINK_LABELS[type ?? ""] ?? "Linked to";
}
