import { test } from "@playwright/test";

import { expectAccessibleInBothThemes, needsStack, signIn } from "./helpers";

needsStack();

test("the alerts page is accessible", async ({ page }) => {
  await signIn(page);
  await page.goto("/alerts");
  await expectAccessibleInBothThemes(page);
});
