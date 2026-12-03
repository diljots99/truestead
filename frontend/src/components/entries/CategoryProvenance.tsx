import { Bot, User } from "lucide-react";

import { confidenceWords } from "@/lib/f05";

/**
 * Who set a line's category: "Automatic · rule name · confidence" or "You chose", with an icon and
 * the words, never colour alone (FR-007, SC-008).
 */
export function CategoryProvenance({
  source,
  ruleName,
  confidence,
}: {
  source: string;
  ruleName?: string | null;
  confidence?: string | null;
}) {
  if (source === "rule") {
    return (
      <span className="inline-flex items-center gap-1 text-sm text-fg-secondary">
        <Bot aria-hidden="true" className="size-4" />
        Automatic · {ruleName ?? "a rule"}
        {confidence ? ` · ${confidenceWords(confidence)}` : ""}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 text-sm text-fg-secondary">
      <User aria-hidden="true" className="size-4" />
      You chose
    </span>
  );
}
