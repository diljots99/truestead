import { expect, test } from "@playwright/test";

import { email, expectAccessibleInBothThemes, password, signIn } from "../documents-helpers";

/** F06 `gold` screen on a running stack with the seeded demo household (see seed_investments). */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("the gold screen opens and is accessible", async ({ page }) => {
  await signIn(page);
  await page.goto("/investments/gold");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/Gold and silver/i);
  await expectAccessibleInBothThemes(page);
});

test("adding gold is accessible", async ({ page }) => {
  await signIn(page);
  await page.goto("/investments/gold/new");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/Add/i);
  await expectAccessibleInBothThemes(page);
});
