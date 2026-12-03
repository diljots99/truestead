import { test } from "@playwright/test";

import { expectAccessibleInBothThemes, needsStack, signIn } from "./helpers";

needsStack();

test("recurring and unusual-spending tabs are accessible", async ({ page }) => {
  await signIn(page);
  await page.goto("/insights");
  await expectAccessibleInBothThemes(page);
  await page.getByRole("tab", { name: /Unusual spending/ }).click();
  await expectAccessibleInBothThemes(page);
});
