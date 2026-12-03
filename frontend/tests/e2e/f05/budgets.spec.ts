import { expect, test } from "@playwright/test";

import { expectAccessibleInBothThemes, needsStack, signIn } from "./helpers";

needsStack();

test("set a budget, see Plan and Actual, and drill down", async ({ page }) => {
  await signIn(page);
  await page.goto("/budgets");
  await page.getByLabel("Category").first().selectOption({ label: "Groceries" });
  await page.getByLabel("Plan for the month (₹)").fill("10000");
  await page.getByRole("button", { name: "Save budget" }).click();
  await expect(page.getByText("Plan").first()).toBeVisible();
  await expect(page.getByText("Actual").first()).toBeVisible();
  await expectAccessibleInBothThemes(page);
  await page.getByRole("link", { name: /Groceries/ }).first().click();
  await expect(page.getByText("What counts toward Actual")).toBeVisible();
});
