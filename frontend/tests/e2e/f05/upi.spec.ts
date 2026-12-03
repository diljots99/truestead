import { test } from "@playwright/test";

import { expectAccessibleInBothThemes, needsStack, signIn } from "./helpers";

needsStack();

test("the UPI page is accessible and every grouping opens", async ({ page }) => {
  await signIn(page);
  await page.goto("/upi");
  await expectAccessibleInBothThemes(page);
  for (const name of ["By UPI ID", "By category", "By account"]) {
    await page.getByRole("tab", { name }).click();
  }
  await expectAccessibleInBothThemes(page);
});
