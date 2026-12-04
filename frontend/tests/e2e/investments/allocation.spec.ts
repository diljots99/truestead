import { expect, test } from "@playwright/test";

import { email, expectAccessibleInBothThemes, password, signIn } from "../documents-helpers";

/** F06 `allocation` screen on a running stack with the seeded demo household (see seed_investments). */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("the allocation screen opens and is accessible", async ({ page }) => {
  await signIn(page);
  await page.goto("/investments/allocation");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/Allocation/i);
  await expectAccessibleInBothThemes(page);
});
