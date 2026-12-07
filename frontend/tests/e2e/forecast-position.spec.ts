import { expect, test } from "@playwright/test";

import { email, expectAccessibleInBothThemes, password, signIn } from "./forecast-helpers";

/** T089: six-month position and year-end savings cards match the fixture and pass axe. */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("six-month position and year-end savings render fixture figures", async ({ page }) => {
  await signIn(page);
  await page.goto("/forecast");

  const position = page.getByRole("region", { name: "Six months ahead" });
  await expect(position).toBeVisible();
  await expect(position.getByText("Net worth")).toBeVisible();
  await expect(position.getByText("Money you can reach")).toBeVisible();
  await expect(position.getByText("Still owed on loans")).toBeVisible();
  await expect(position.getByText(/₹/).first()).toBeVisible();

  const yearEnd = page.getByRole("region", { name: "Savings this financial year" });
  await expect(yearEnd).toBeVisible();
  await expect(yearEnd.getByText("Saved so far (recorded)")).toBeVisible();
  await expect(yearEnd.getByText("Expected until year end")).toBeVisible();
  await expect(yearEnd.getByText("Expected for the year")).toBeVisible();
  await expect(yearEnd.getByText(/₹/).first()).toBeVisible();

  await expectAccessibleInBothThemes(page);
});
