import { expect, test } from "@playwright/test";

import { email, password } from "../e2e/documents-helpers";
import { expectAccessibleInBothThemes, signIn } from "../e2e/f05/helpers";

/**
 * specs/026 T023: the new navigation, with the switch on (cookie `ts-ux=new`), checked by axe and by
 * keyboard at phone and laptop widths. Needs the stack and a development household.
 */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test.beforeEach(async ({ page, baseURL }) => {
  await signIn(page);
  await page.context().addCookies([{ name: "ts-ux", value: "new", url: baseURL ?? "http://localhost:3000" }]);
});

const ROUTES = ["/", "/review", "/transactions", "/accounts", "/dues", "/budgets", "/documents", "/settings/design", "/all-screens", "/soon/payments"];

for (const route of ROUTES) {
  test(`axe finds nothing on ${route} in the new design`, async ({ page }) => {
    await page.goto(route);
    await expectAccessibleInBothThemes(page);
  });
}

test("the current place is marked", async ({ page }) => {
  await page.goto("/budgets");
  await expect(page.locator("a[aria-current=page]").first()).toBeVisible();
});

test("Ctrl+K opens find anything and Enter opens the page, keyboard only", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("Control+k");
  await expect(page.getByRole("dialog", { name: "Find anything" })).toBeVisible();
  await page.keyboard.type("net worth");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/net-worth$/);
});

test("the old address /triage opens inside the new frame", async ({ page }) => {
  await page.goto("/triage");
  await expect(page.getByRole("navigation", { name: "Quick links" }).or(page.getByRole("navigation", { name: "Main" })).first()).toBeAttached();
  await expect(page.getByRole("heading", { name: "Categorise" })).toBeVisible();
});

test.describe("phone", () => {
  test.use({ viewport: { width: 375, height: 812 } });
  test("the bottom bar reaches any place in two taps", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "More" }).click();
    await page.getByRole("link", { name: "Plan" }).click();
    await expect(page).toHaveURL(/\/budgets$/);
  });
  test("no sideways scroll at 320 px", async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 700 });
    for (const route of ["/", "/transactions", "/review"]) {
      await page.goto(route);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
      expect(overflow, route).toBe(false);
    }
  });
});

test("turning the new design off brings the old frame back", async ({ page }) => {
  await page.goto("/settings/design");
  await page.getByRole("button", { name: "Go back to the old design" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
});
