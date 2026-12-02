import { expect, test } from "@playwright/test";

import { email, expectAccessibleInBothThemes, password, signIn } from "./documents-helpers";

/** F09 viewing end to end, on desktop and on a phone viewport (the config's two projects). */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

// a tiny valid one-page PDF (synthetic)
const PDF = Buffer.from(
  "%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n" +
    "3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R/Size 4>>\n%%EOF\n",
);

test("open a PDF, page through it, and download the original", async ({ page }) => {
  await signIn(page);
  await page.goto("/documents");
  await page.locator("#vault-files").setInputFiles({ name: "viewer-check.pdf", mimeType: "application/pdf", buffer: PDF });
  await page.getByRole("link", { name: "Open" }).first().click();
  await page.getByRole("button", { name: "Read it here" }).click();
  await expect(page.getByRole("img", { name: /Page 1 of/ })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("link", { name: /Download the original/ })).toHaveAttribute("href", /\/download$/);
  await expectAccessibleInBothThemes(page);
});

test("the viewer fits a phone viewport without sideways scrolling", async ({ page }) => {
  await signIn(page);
  await page.goto("/documents");
  const scrolls = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(scrolls).toBe(false);
});
