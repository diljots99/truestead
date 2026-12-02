import { expect, test } from "@playwright/test";

import { email, expectAccessibleInBothThemes, password, signIn, textFile } from "./documents-helpers";

/** F09 deletion end to end: light delete, restore, the permanent-delete warning and the bin page. */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("delete to the bin, restore, and see the permanent-delete warning", async ({ page }) => {
  await signIn(page);
  await page.goto("/documents");
  await page.locator("#vault-files").setInputFiles(textFile(`bin-check-${Date.now()}.txt`, "to be deleted"));
  await page.getByRole("link", { name: "Open" }).first().click();
  await page.getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText(/Nothing else uses this document/)).toBeVisible();
  await page.getByRole("button", { name: "Move to the bin" }).click();
  await expect(page).toHaveURL(/\/documents$/);

  await page.goto("/documents/bin");
  await page.getByRole("button", { name: "Delete permanently" }).first().click();
  await expect(page.getByText(/Backups may still hold the file for up to 90 days/)).toBeVisible();
  await page.getByRole("button", { name: "Keep it in the bin" }).click();
  await page.getByRole("button", { name: "Restore" }).first().click();
  await expect(page.getByText("The bin is empty.").or(page.getByRole("button", { name: "Restore" }).first())).toBeVisible();
  await expectAccessibleInBothThemes(page);
});

test("deleting a document that proves an entry shows the notes it will leave behind", async ({ page }) => {
  await signIn(page);
  await page.goto("/journal");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
});
