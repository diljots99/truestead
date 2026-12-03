"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { newIdempotencyKey } from "@/lib/api/client";
import { type SendResult, sendInvestments } from "@/lib/investmentsClient";

/** Shared state for the investment forms: busy, the problem text, and a stable retry key. */
export function useAction() {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  async function run(
    method: "POST" | "PUT" | "PATCH",
    path: string,
    body: unknown,
    after?: (result: SendResult) => void,
  ): Promise<boolean> {
    setBusy(true);
    setProblem(null);
    const result = await sendInvestments(method, path, body, key.current);
    setBusy(false);
    if (!result.ok) {
      setProblem(String(result.problem));
      return false;
    }
    key.current = newIdempotencyKey();
    after?.(result);
    router.refresh();
    return true;
  }

  return { run, problem, setProblem, busy };
}
