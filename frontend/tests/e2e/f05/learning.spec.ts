import { expect, test } from "@playwright/test";

import { expectAccessibleInBothThemes, needsStack, signIn } from "./helpers";

needsStack();

test("a rule is proposed, accepted and applied to earlier lines", async ({ page }) => {
  await signIn(page);
  await page.goto("/rules/proposals");
  await expectAccessibleInBothThemes(page);
  const accept = page.getByRole("button", { name: "Always use this" }).first();
  if ((await accept.count()) === 0) test.skip(true, "No proposed rule in this household yet.");
  await accept.click();
  await expect(page.getByText(/Rule saved/)).toBeVisible();
  await page.getByRole("button", { name: "Apply to earlier lines" }).click();
  await expect(page.getByRole("button", { name: /Change \d+ lines/ })).toBeVisible();
});

test("rules and settings pages are accessible", async ({ page }) => {
  await signIn(page);
  for (const path of ["/rules", "/rules/payees", "/settings/categorisation"]) {
    await page.goto(path);
    await expectAccessibleInBothThemes(page);
  }
});
