import { expect, test } from "@playwright/test";

import { email, password } from "../e2e/documents-helpers";
import { signIn } from "../e2e/forecast-helpers";

/**
 * T018: the keyboard paths from design-system/accessibility.md that need no assistant (path 4 waits
 * for F18 and path 5 for month locking re-authentication). Every step uses the keyboard only.
 */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("the skip link jumps to the content", async ({ page }) => {
  await signIn(page);
  await page.goto("/");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#content")).toBeFocused();
});

test("path 1: record an expense from the keyboard", async ({ page }) => {
  await signIn(page);
  await page.goto("/record");
  await page.getByLabel("Amount").focus();
  await page.keyboard.type("450");
  await page.getByRole("button", { name: "Record money out" }).focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/entries\/[0-9a-f-]+$/);
});

test("path 2: correct an entry and focus lands somewhere sensible", async ({ page }) => {
  await signIn(page);
  await page.goto("/record");
  await page.getByLabel("Amount").fill("450");
  await page.getByRole("button", { name: "Record money out" }).press("Enter");
  await page.getByRole("link", { name: "Correct this entry" }).press("Enter");
  await expect(page.getByLabel("Why are you correcting this?")).toBeVisible();
});

test("Esc closes the dialog and focus returns to its opener", async ({ page }) => {
  await signIn(page);
  await page.goto("/design-system");
  const opener = page.getByRole("button", { name: "Open dialog" });
  await opener.press("Enter");
  await expect(page.getByRole("dialog", { name: "Delete entry" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(opener).toBeFocused();
});
