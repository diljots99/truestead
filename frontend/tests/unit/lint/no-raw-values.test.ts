import { Linter } from "eslint";
import { describe, expect, it } from "vitest";

// @ts-expect-error: plain ESM rule module without type declarations
import plugin from "../../../tools/eslint-rules/no-raw-design-values.mjs";

const linter = new Linter();
const config = [
  {
    files: ["**/*.tsx"],
    languageOptions: { parserOptions: { ecmaFeatures: { jsx: true } } },
    plugins: { truestead: plugin },
    rules: { "truestead/no-raw-design-values": "error" },
  },
];

function lint(code: string) {
  return linter.verify(code, config, { filename: "x.tsx" });
}

describe("no-raw-design-values", () => {
  it.each([
    ['const c = "#12564F";', "raw colour"],
    ['const c = "rgb(1 2 3)";', "raw colour"],
    ['const x = <div className="bg-teal-700" />;', "palette class"],
    ['const x = <div className="p-4 hover:text-gray-500" />;', "palette class with a variant"],
    ['const x = <div className="border-white" />;', "palette class without a shade"],
    ['const x = <div className="p-[13px]" />;', "arbitrary px"],
    ['const x = <div className="text-[#333]" />;', "arbitrary colour"],
    ["const x = <div className={`bg-red-50 ${a}`} />;", "template literal"],
    ['const x = <div style={{ color: "#fff" }} />;', "inline style colour"],
  ])("rejects %s (%s)", (code) => {
    expect(lint(code).length).toBeGreaterThan(0);
  });

  it.each([
    ['const x = <div className="bg-action-primary text-fg-secondary p-4 rounded-card" />;'],
    ['const x = <div className="max-h-[80vh] sm:grid-cols-[1fr_auto]" />;'],
    ['const x = <div style={{ color: "var(--ts-color-text-primary)" }} />;'],
    ['const x = <div style={{ width: 12 }} />;'],
    ['const href = "#main-content"; const n = 3;'],
    ["const x = `plain ${a}`;"],
  ])("accepts %s", (code) => {
    expect(lint(code)).toEqual([]);
  });

  it("explains the fix in the message", () => {
    expect(lint('const c = "#12564F";')[0].message).toContain("token utility");
  });
});
