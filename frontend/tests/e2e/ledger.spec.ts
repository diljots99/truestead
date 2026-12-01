import { expect, test } from "@playwright/test";

/**
 * F01 end-to-end flow: sign in, record an expense, correct it, see the account balance, check the
 * trial balance, bulk-categorise. Needs the whole stack running (Django, Next.js, PostgreSQL) and a
 * development household: run `manage.py seed_dev_household`, then export the values it writes to
 * `.env.dev-users` as E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD. Nothing here is a real credential.
 */
const email = process.env.E2E_OWNER_EMAIL;
const password = process.env.E2E_OWNER_PASSWORD;

test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("record, correct, check balances and categorise in bulk", async ({ page }) => {
  // sign in through the allauth pages served on the same origin
  await page.goto("/accounts/login/?next=/");
  await page.getByLabel(/email/i).fill(email ?? "");
  await page.getByLabel(/password/i).fill(password ?? "");
  await page.getByRole("button", { name: /sign in/i }).click();

  // record an expense
  await page.goto("/record");
  await page.getByLabel("Amount").fill("450");
  await page.getByLabel("Paid from").selectOption({ label: "HDFC Savings" });
  await page.getByLabel(/Note/).fill("Weekly vegetables");
  await page.getByRole("button", { name: "Record money out" }).click();
  await expect(page).toHaveURL(/\/entries\/[0-9a-f-]+$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("₹450.00");

  // correct it: wrong amount, should have been 540
  await page.getByRole("link", { name: "Correct this entry" }).click();
  await page.getByLabel("Why are you correcting this?").fill("Typed the wrong amount");
  await page.getByLabel("Amount").fill("540");
  await page.getByRole("button", { name: /Correct/ }).click();
  await expect(page.getByText(/Reversed|Corrected/).first()).toBeVisible();

  // the account balance reflects the replacement, not the original
  await page.goto("/accounts");
  await page.getByRole("link", { name: "HDFC Savings" }).click();
  await expect(page.getByText("₹540.00").first()).toBeVisible();

  // the trial balance still nets to zero
  await page.goto("/trial-balance");
  const totals = page.getByRole("row", { name: /Totals \(INR\)/ });
  const cells = await totals.getByRole("cell").allTextContents();
  expect(cells[0]).toBe(cells[1]);

  // bulk categorise whatever is uncategorised
  await page.goto("/review");
  const boxes = page.getByRole("checkbox");
  if ((await boxes.count()) > 0) {
    await boxes.first().check();
    await page.getByLabel(/Category/).selectOption({ label: "Groceries" });
    await page.getByRole("button", { name: /Apply|Categorise/ }).click();
    await expect(page.getByRole("status")).toContainText(/categor/i);
  }
});
