import { expect, test } from "@playwright/test";

import { email, expectAccessibleInBothThemes, password, signIn } from "../documents-helpers";

/** F06 `portfolio` screen on a running stack with the seeded demo household (see seed_investments). */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("the portfolio screen opens and is accessible", async ({ page }) => {
  await signIn(page);
  await page.goto("/investments");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/Investments/i);
  await expectAccessibleInBothThemes(page);
});

test("a holding form opens", async ({ page }) => {
  await signIn(page);
  await page.goto("/investments/holdings/new");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/Add/i);
  await expectAccessibleInBothThemes(page);
});
