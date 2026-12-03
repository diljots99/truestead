"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { csrfToken } from "@/lib/api/client";
import { problemText } from "@/lib/categories";

/** Send one change to the API, show its plain-language refusal, and refresh the page on success. */
export function useSend() {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);

  async function send(method: string, url: string, body?: unknown): Promise<boolean> {
    setProblem(null);
    const response = await fetch(`/api/v1${url}`, {
      method,
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken(),
        "Idempotency-Key": crypto.randomUUID(),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (!response.ok) {
      const error = (await response.json().catch(() => null)) as unknown;
      setProblem(problemText(error, "Couldn't save that. Check your connection and try again."));
      return false;
    }
    router.refresh();
    return true;
  }

  return { send, problem };
}

/** Whole numbers from "7, 2, 0": blanks and anything else are dropped. */
export function parseDays(text: string): number[] {
  return text
    .split(",")
    .map((part) => part.trim())
    .filter((part) => /^\d+$/.test(part))
    .map(Number);
}
