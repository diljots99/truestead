import type { components } from "@/lib/api/schema";

export type DocumentSummary = components["schemas"]["DocumentSummary"];
export type DocumentDetail = components["schemas"]["DocumentDetail"];

/** Size as people say it: "1.4 MB". Plain integer maths on bytes, no money involved. */
export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export const MAX_UPLOAD_BYTES = 50 * 1024 * 1024;
export const MAX_BATCH = 50;
export const PARALLEL_UPLOADS = 4;

/** What the owner sees for a text-reading status: an icon is added by the badge, never colour alone. */
export const EXTRACTION_WORDS: Record<string, string> = {
  pending: "Reading text",
  done: "Searchable",
  partial: "Partly searchable",
  failed: "Couldn't read text",
  no_text: "No text found",
  locked: "Password protected",
};

/** "30 Nov 2026", or "Date not set" when it is unknown (never defaulted to the upload date). */
export function documentDate(value: string | null | undefined): string {
  if (!value) return "Date not set";
  const d = new Date(`${value.slice(0, 10)}T00:00:00Z`);
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
}

export const TYPE_LABEL_FALLBACK = "Type not set";
