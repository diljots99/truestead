"use client";

import { ChevronLeft, ChevronRight, Download, Lock, ShieldAlert, ZoomIn, ZoomOut } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";

type State =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "ready"; token: string; pages: number }
  | { kind: "reauth" }
  | { kind: "locked" }
  | { kind: "not-viewable" }
  | { kind: "error"; message: string };

const WIDTHS = [600, 1000, 1500];

export interface PageOverlay {
  page: number;
  /** x0, y0, x1, y1 as fractions of the page, origin top left (F03 review screen). */
  bbox: [number, number, number, number];
}

/**
 * Reads a stored document page by page. Pages are images rendered on the server and fetched as
 * blobs with a short-lived token in a header (never in the URL); nothing is cached by the browser.
 * The original is always one click away through Download.
 */
export function DocumentViewer({
  documentId,
  title,
  overlay = null,
}: {
  documentId: string;
  title: string;
  overlay?: PageOverlay | null;
}) {
  const [state, setState] = useState<State>({ kind: "idle" });
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(1);
  const [image, setImage] = useState<string | null>(null);
  const [loadingPage, setLoadingPage] = useState(false);
  const [pageError, setPageError] = useState(false);
  const cache = useRef(new Map<string, string>());

  useEffect(() => {
    // Jump to the page of the highlighted line once the document is open.
    if (state.kind === "ready" && overlay && overlay.page !== page) {
      void show(overlay.page, state.token, state.pages, zoom);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [overlay?.page, state.kind]);

  useEffect(() => {
    const urls = cache.current;
    return () => {
      urls.forEach((u) => URL.revokeObjectURL(u));
      urls.clear();
    };
  }, []);

  async function fetchPage(n: number, token: string, width: number): Promise<string> {
    const key = `${n}:${width}`;
    const hit = cache.current.get(key);
    if (hit) return hit;
    const response = await fetch(`/api/v1/documents/${documentId}/pages/${n}?width=${width}`, {
      credentials: "same-origin",
      headers: { "X-View-Token": token },
    });
    if (!response.ok) throw new Error("page");
    const url = URL.createObjectURL(await response.blob());
    cache.current.set(key, url);
    return url;
  }

  async function show(n: number, token: string, pages: number, level: number) {
    const width = WIDTHS[level] as number;
    setPage(n);
    setZoom(level);
    setLoadingPage(true);
    setPageError(false);
    try {
      setImage(await fetchPage(n, token, width));
      if (n < pages) void fetchPage(n + 1, token, width).catch(() => undefined); // prefetch
    } catch {
      setPageError(true);
    }
    setLoadingPage(false);
  }

  async function open() {
    setState({ kind: "loading" });
    try {
      const response = await fetch(`/api/v1/documents/${documentId}/open`, {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRFToken": csrfToken() },
      });
      const body = (await response.json().catch(() => ({}))) as { token?: string; page_count?: number; code?: string; detail?: string };
      if (response.ok && body.token) {
        const pages = body.page_count ?? 1;
        setState({ kind: "ready", token: body.token, pages });
        await show(1, body.token, pages, 1);
        return;
      }
      if (body.code === "reauthentication_required") return setState({ kind: "reauth" });
      if (body.code === "document_locked") return setState({ kind: "locked" });
      if (body.code === "not_viewable_in_app") return setState({ kind: "not-viewable" });
      setState({ kind: "error", message: body.detail ?? "Couldn't open this document." });
    } catch {
      setState({ kind: "error", message: "Check your connection and try again." });
    }
  }

  const download = (
    <a href={`/api/v1/documents/${documentId}/download`} className={`${BUTTON_SECONDARY} inline-flex items-center gap-2`}>
      <Download aria-hidden="true" className="size-4" /> Download the original
    </a>
  );

  if (state.kind === "idle") {
    return (
      <div className="space-y-2">
        <button type="button" onClick={() => void open()} className={BUTTON_SECONDARY}>
          Read it here
        </button>
        <span className="ms-2">{download}</span>
      </div>
    );
  }
  if (state.kind === "loading") return <div aria-busy="true" className="h-64 animate-pulse rounded-card bg-bg-hover" role="status" aria-label="Opening the document" />;
  if (state.kind === "reauth") {
    return (
      <Alert tone="warning" title="Confirm it's you to open this sensitive document">
        <a className="underline" href={`/api/auth/reauthenticate/?next=${encodeURIComponent(window.location.pathname)}`}>
          Confirm it&apos;s you
        </a>
      </Alert>
    );
  }
  if (state.kind === "locked") {
    return (
      <Alert tone="info" title="This file is password protected">
        <span className="inline-flex items-center gap-1">
          <Lock aria-hidden="true" className="size-4" /> Enter its password below to read it here.
        </span>
        <div className="mt-2">{download}</div>
      </Alert>
    );
  }
  if (state.kind === "not-viewable") {
    return (
      <Alert tone="info" title="This kind of file can't be shown here">
        <div className="mt-2">{download}</div>
      </Alert>
    );
  }
  if (state.kind === "error") {
    return (
      <Alert tone="danger" title="Couldn't show this document" live>
        {state.message}
        <div className="mt-2 flex gap-2">
          <button type="button" onClick={() => void open()} className={BUTTON_SECONDARY}>
            Try again
          </button>
          {download}
        </div>
      </Alert>
    );
  }
  return (
    <section aria-label={`Viewer for ${title}`} className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" aria-label="Previous page" disabled={page <= 1} onClick={() => void show(page - 1, state.token, state.pages, zoom)} className={BUTTON_SECONDARY}>
          <ChevronLeft aria-hidden="true" className="size-4" />
        </button>
        <span aria-live="polite" className="text-sm">
          Page {page} of {state.pages}
        </span>
        <button type="button" aria-label="Next page" disabled={page >= state.pages} onClick={() => void show(page + 1, state.token, state.pages, zoom)} className={BUTTON_SECONDARY}>
          <ChevronRight aria-hidden="true" className="size-4" />
        </button>
        <button type="button" aria-label="Zoom out" disabled={zoom <= 0} onClick={() => void show(page, state.token, state.pages, zoom - 1)} className={BUTTON_SECONDARY}>
          <ZoomOut aria-hidden="true" className="size-4" />
        </button>
        <button type="button" aria-label="Zoom in" disabled={zoom >= WIDTHS.length - 1} onClick={() => void show(page, state.token, state.pages, zoom + 1)} className={BUTTON_SECONDARY}>
          <ZoomIn aria-hidden="true" className="size-4" />
        </button>
        {download}
      </div>
      <div
        tabIndex={0}
        aria-busy={loadingPage || undefined}
        onKeyDown={(e) => {
          if (e.key === "ArrowRight" && page < state.pages) void show(page + 1, state.token, state.pages, zoom);
          if (e.key === "ArrowLeft" && page > 1) void show(page - 1, state.token, state.pages, zoom);
        }}
        className="max-h-[80vh] overflow-auto rounded-card border border-line-subtle bg-surface p-2"
      >
        {pageError ? (
          <Alert tone="danger" title="Couldn't show this page" live>
            <button type="button" onClick={() => void show(page, state.token, state.pages, zoom)} className="underline">
              Try again
            </button>
          </Alert>
        ) : loadingPage || !image ? (
          <div className="h-96 animate-pulse bg-bg-hover" />
        ) : (
          <PageImage src={image} alt={`Page ${page} of ${state.pages} of ${title}`} overlay={overlay && overlay.page === page ? overlay : null} />
        )}
      </div>
      <p className="flex items-center gap-1 text-xs text-fg-muted">
        <ShieldAlert aria-hidden="true" className="size-3" /> Shown as a picture; the original is never changed.
      </p>
    </section>
  );
}

/** The page picture; with a highlighted line it is wrapped so the box sits on the picture itself. */
function PageImage({ src, alt, overlay }: { src: string; alt: string; overlay: PageOverlay | null }) {
  /* eslint-disable-next-line @next/next/no-img-element */
  const picture = <img src={src} alt={alt} className="mx-auto h-auto max-w-full" />;
  if (!overlay) return picture;
  return (
    <div className="relative mx-auto w-fit max-w-full">
      {picture}
      <span
        data-testid="line-overlay"
        aria-hidden="true"
        className="pointer-events-none absolute rounded-control border-2 border-action-primary bg-selected"
        style={{
          left: `${overlay.bbox[0] * 100}%`,
          top: `${overlay.bbox[1] * 100}%`,
          width: `${(overlay.bbox[2] - overlay.bbox[0]) * 100}%`,
          height: `${(overlay.bbox[3] - overlay.bbox[1]) * 100}%`,
        }}
      />
    </div>
  );
}
