import { Fragment } from "react";

import type { components } from "@/lib/api/schema";

type Snippet = components["schemas"]["Snippet"];

/** An excerpt with the matched words marked. `dir="auto"` keeps Urdu and Pashto in reading order. */
export function SearchSnippet({ snippet }: { snippet: Snippet }) {
  const parts: Array<{ text: string; hit: boolean }> = [];
  let at = 0;
  for (const { start, end } of [...snippet.ranges].sort((a, b) => a.start - b.start)) {
    if (start < at) continue;
    if (start > at) parts.push({ text: snippet.text.slice(at, start), hit: false });
    parts.push({ text: snippet.text.slice(start, end), hit: true });
    at = end;
  }
  if (at < snippet.text.length) parts.push({ text: snippet.text.slice(at), hit: false });
  return (
    <p className="text-sm text-fg-secondary">
      {snippet.page ? <span className="me-2 text-xs text-fg-muted">Page {snippet.page}</span> : null}
      <bdi dir="auto">
        {parts.map((part, i) =>
          part.hit ? (
            <mark key={i} className="rounded-control bg-warning-bg px-0.5 text-fg-primary">
              {part.text}
            </mark>
          ) : (
            <Fragment key={i}>{part.text}</Fragment>
          ),
        )}
      </bdi>
    </p>
  );
}
