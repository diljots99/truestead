import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

/**
 * T032: DESIGN_RULES.md lists the component inventory. Every component exported from
 * src/components/ui and src/components/truestead must be named there (directly or through the alias
 * below), so adding a component without updating the rules fails this test.
 */
const rules = readFileSync(path.resolve(__dirname, "../../../DESIGN_RULES.md"), "utf-8").toLowerCase();

const modules = import.meta.glob(["@/components/ui/**/*.tsx", "@/components/truestead/**/*.tsx"], { eager: true }) as Record<
  string,
  Record<string, unknown>
>;

/** Export name -> the word the inventory uses for it. */
const ALIASES: Record<string, string> = {
  DataTable: "Table",
  RadioGroup: "Radio",
  FormLayout: "Form layout",
  EmptyState: "Empty State",
  ToastProvider: "Toast",
  FactStatusHistory: "FactStatusBadge",
  Freshness: "Freshness line",
  Conversation: "conversation",
  UserMessage: "conversation",
  AnswerMessage: "conversation",
  InterpretationLine: "interpretation line",
  Citation: "inline citation",
  Sources: "inline citation",
  NotInTheData: "not in the data",
  ProcessingLabel: "processing-location label",
  DeclinedAction: "not in the data",
  ClarifyingQuestion: "clarifying question",
  SuggestionAwaitingConfirmation: "suggestion awaiting confirmation",
};

/** Not components: helpers, hooks, constants and types exported next to them. */
const NOT_COMPONENTS = new Set(["daysBetween", "STALE_AFTER_DAYS", "FIELD", "BUTTON_PRIMARY", "BUTTON_SECONDARY"]);

describe("DESIGN_RULES.md inventory", () => {
  const exported = Object.entries(modules).flatMap(([file, mod]) =>
    Object.keys(mod)
      .filter((name) => /^[A-Z]/.test(name) && !NOT_COMPONENTS.has(name) && typeof mod[name] !== "string")
      .map((name) => ({ file, name })),
  );

  it("finds the components", () => {
    expect(exported.length).toBeGreaterThan(25);
  });

  it.each(exported.map((e) => [e.name, e.file]))("%s is in the inventory (%s)", (name) => {
    const word = (ALIASES[name] ?? name).toLowerCase();
    expect(rules, `add "${ALIASES[name] ?? name}" to the inventory in DESIGN_RULES.md`).toContain(word);
  });
});
