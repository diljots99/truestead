import { test } from "@playwright/test";

import { expectAccessibleInBothThemes, signIn } from "../e2e/f05/helpers";
import { email, password } from "../e2e/documents-helpers";

/**
 * T017 (SC-001): axe finds zero violations on the component gallery and every main route, in light
 * and dark mode. Needs the stack and a development household (see seed_dev_household).
 */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

const ROUTES = [
  "/design-system",
  "/",
  "/net-worth",
  "/accounts",
  "/record",
  "/review",
  "/triage",
  "/budgets",
  "/cards",
  "/loans",
  "/investments",
  "/obligations",
  "/reports",
  "/goals",
  "/forecast",
  "/documents",
  "/settings/notifications",
];

for (const route of ROUTES) {
  test(`no axe violations on ${route}`, async ({ page }) => {
    await signIn(page);
    await page.goto(route);
    await page.waitForLoadState("networkidle");
    await expectAccessibleInBothThemes(page);
  });
}

test("an unlabelled input fails the gate (the gate can actually fail)", async ({ page }) => {
  await signIn(page);
  await page.goto("/design-system");
  await page.evaluate(() => {
    const input = document.createElement("input");
    input.type = "text";
    document.body.appendChild(input);
  });
  await test.step("axe reports it", async () => {
    await page.emulateMedia({ colorScheme: "light" });
    const { default: AxeBuilder } = await import("@axe-core/playwright");
    const results = await new AxeBuilder({ page }).analyze();
    test.expect(results.violations.length).toBeGreaterThan(0);
  });
});
