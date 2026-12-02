import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ExtractionStatusBadge } from "@/components/documents/ExtractionStatusBadge";
import { SearchSnippet } from "@/components/documents/SearchSnippet";
import { documentDate, EXTRACTION_WORDS, fileSize } from "@/lib/documents";

describe("lib/documents", () => {
  it("writes sizes and dates the way people say them", () => {
    expect(fileSize(10)).toBe("10 B");
    expect(fileSize(2048)).toBe("2.0 KB");
    expect(fileSize(5 * 1024 * 1024)).toBe("5.0 MB");
    expect(documentDate("2026-11-30")).toBe("30 Nov 2026");
    expect(documentDate("2026-11-30T05:00:00Z")).toBe("30 Nov 2026");
    expect(documentDate(null)).toBe("Date not set");
    expect(documentDate(undefined)).toBe("Date not set");
  });
});

describe("ExtractionStatusBadge", () => {
  it.each(Object.keys(EXTRACTION_WORDS))("shows a word for %s", (status) => {
    render(<ExtractionStatusBadge status={status} />);
    expect(screen.getByText(EXTRACTION_WORDS[status])).toBeInTheDocument();
  });
  it("falls back to the raw status and a neutral icon", () => {
    render(<ExtractionStatusBadge status="strange" />);
    expect(screen.getByText("strange")).toBeInTheDocument();
  });
});

describe("SearchSnippet", () => {
  it("marks the matched words and keeps the text direction automatic", () => {
    const { container } = render(<SearchSnippet snippet={{ page: 2, text: "رسید چائے اور سموسہ", ranges: [{ start: 14, end: 19 }, { start: 0, end: 4 }] }} />);
    expect(screen.getByText("Page 2")).toBeInTheDocument();
    const marks = container.querySelectorAll("mark");
    expect(Array.from(marks).map((m) => m.textContent)).toEqual(["رسید", "سموسہ"]);
    expect(container.querySelector("bdi")).toHaveAttribute("dir", "auto");
  });
  it("shows plain text with no ranges and ignores overlapping ranges", () => {
    const { container } = render(<SearchSnippet snippet={{ text: "chai and samosa", ranges: [{ start: 0, end: 4 }, { start: 2, end: 6 }] }} />);
    expect(container.querySelectorAll("mark")).toHaveLength(1);
    expect(screen.queryByText(/Page/)).not.toBeInTheDocument();
    expect(container.textContent).toBe("chai and samosa");
  });
});
