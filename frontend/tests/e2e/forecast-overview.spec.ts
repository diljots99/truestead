import { expect, test } from "@playwright/test";

import { email, expectAccessibleInBothThemes, password, signIn } from "./forecast-helpers";

/** T045: /forecast overview on the seeded fixture, keyboard chart-to-table toggle, axe in both themes. */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("overview shows horizons, projection labels, ranges and keyboard table view", async ({ page }) => {
  await signIn(page);
  await page.goto("/forecast");

  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Where your money is heading");
  await expect(page.getByText("Projection", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("An estimate, not a record.")).toBeVisible();

  for (const label of ["In 30 days", "In 60 days", "In 90 days", "In 6 months", "In 12 months"]) {
    await expect(page.getByRole("heading", { level: 2, name: label })).toBeVisible();
  }
  await expect(page.getByText(/(estimate)|Could be ₹/).first()).toBeVisible();

  const toggle = page.getByRole("button", { name: "Show as a table" });
  await toggle.focus();
  await expect(toggle).toBeFocused();
  await page.keyboard.press("Enter");

  const table = page.getByRole("table", { name: "Money over the next year" });
  await expect(table).toBeVisible();
  await expect(table.getByRole("columnheader", { name: "Date" })).toBeVisible();
  await expect(table.getByRole("columnheader", { name: "Expected" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Show the chart" })).toBeVisible();

  await expectAccessibleInBothThemes(page);
});

test("expected items page lists projected entries and passes axe", async ({ page }) => {
  await signIn(page);
  await page.goto("/forecast/items");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("What is expected");
  await expect(page.getByRole("table", { name: "Money expected to come in and go out" })).toBeVisible();
  await expectAccessibleInBothThemes(page);
});
