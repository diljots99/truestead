import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";
import truestead from "./tools/eslint-rules/no-raw-design-values.mjs";

// Money is exact decimal text from the API ({ amount: "450.00", currency: "INR" }). Arithmetic
// on it in the browser would go through floating point, so it is banned: totals come from the
// API, and display goes through src/lib/format/money.ts (research R5, T008).
const MONEY_ARITHMETIC = [
  {
    selector:
      "BinaryExpression[operator=/^[-+*/%]$/] > MemberExpression[property.name=/^(amount|balance|total|debit|credit)$/]",
    message: "No arithmetic on money values: use totals from the API or decimal.js via lib/format/money.",
  },
  {
    selector: "CallExpression[callee.name=/^(parseFloat|Number)$/] MemberExpression[property.name='amount']",
    message: "Never turn money into a float: keep it as a decimal string.",
  },
];

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    files: ["src/**/*.{ts,tsx}"],
    ignores: ["src/lib/format/money.ts"],
    rules: { "no-restricted-syntax": ["error", ...MONEY_ARITHMETIC] },
  },
  {
    files: ["src/**/*.{ts,tsx}"],
    plugins: { truestead },
    rules: { "truestead/no-raw-design-values": "error" },
  },
  globalIgnores([
    ".next/**",
    "out/**",
    "build/**",
    "coverage/**",
    "next-env.d.ts",
    "src/lib/api/schema.d.ts",
  ]),
]);

export default eslintConfig;
