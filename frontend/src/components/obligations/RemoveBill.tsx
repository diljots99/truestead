"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { FormProblem } from "@/components/obligations/Problem";
import { Button } from "@/components/ui/Button";
import { useSend } from "@/lib/useSend";

/** Take one bill off the list. It is kept as cancelled, so it can be put back. */
export function RemoveBill({ occurrenceId, closed, paid }: { occurrenceId: string; closed: boolean; paid: boolean }) {
  const router = useRouter();
  const { send, problem } = useSend();
  const [asked, setAsked] = useState(false);
  if (closed) return null;

  async function remove() {
    if (paid) {
      setAsked(true);
      return;
    }
    const removed = await send("POST", `/occurrences/${occurrenceId}/waive`, {
      outcome: "cancelled",
      reason: "Removed",
    });
    if (removed) router.push("/upcoming");
  }

  return (
    <div className="space-y-2">
      <FormProblem text={asked ? "Reverse its payment first." : problem} />
      <Button variant="ghost" onClick={() => void remove()}>
        Remove bill
      </Button>
    </div>
  );
}
