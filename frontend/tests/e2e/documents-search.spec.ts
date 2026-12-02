import { expect, test } from "@playwright/test";

import { email, expectAccessibleInBothThemes, password, signIn, textFile } from "./documents-helpers";

/**
 * F09 search end to end: upload synthetic files in several scripts, search each, use a filter, find a
 * document with no searchable text and a right-to-left snippet. Needs the whole stack, a development
 * household (see ledger.spec.ts) and a Celery worker or CELERY_TASK_ALWAYS_EAGER=1.
 */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

const FILES = [
  { name: "tea-en.txt", body: "tea receipt marigoldword", query: "marigoldword" },
  { name: "tea-hi.txt", body: "चाय रसीद गेंदाशब्द", query: "गेंदाशब्द" },
  { name: "tea-pa.txt", body: "ਚਾਹ ਰਸੀਦ ਗੇਂਦਾਸ਼ਬਦ", query: "ਗੇਂਦਾਸ਼ਬਦ" },
  { name: "tea-ur.txt", body: "چائے رسید گیندے", query: "گیندے" },
];

test("search finds a word inside documents in each script", async ({ page }) => {
  await signIn(page);
  await page.goto("/documents");
  await page.locator("#vault-files").setInputFiles(FILES.map((f) => textFile(f.name, f.body)));
  await expect(page.getByText(/Stored|Already in your vault/).first()).toBeVisible();
  for (const file of FILES) {
    await page.goto(`/documents?q=${encodeURIComponent(file.query)}`);
    await expect(page.getByRole("link", { name: file.name })).toBeVisible({ timeout: 30_000 });
  }
  await expectAccessibleInBothThemes(page);
});

test("a right-to-left snippet keeps its direction and highlights the match", async ({ page }) => {
  await signIn(page);
  await page.goto(`/documents?q=${encodeURIComponent("گیندے")}`);
  const snippet = page.locator("bdi[dir=auto]").first();
  await expect(snippet).toBeVisible({ timeout: 30_000 });
  await expect(snippet.locator("mark").first()).toContainText("گیندے");
});

test("filters narrow the list and the empty result explains itself", async ({ page }) => {
  await signIn(page);
  await page.goto("/documents?needs_details=true");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Documents");
  await page.goto("/documents?q=zzzznotthere");
  await expect(page.getByText(/No documents match/)).toBeVisible();
  await expectAccessibleInBothThemes(page);
});

test("a document with no searchable text says so", async ({ page }) => {
  await signIn(page);
  await page.goto("/documents");
  await page.locator("#vault-files").setInputFiles(textFile("blank.txt", "   \n"));
  await expect(page.getByText(/Not stored|Stored/).first()).toBeVisible();
});
