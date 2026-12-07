import { expect, test } from "@playwright/test";

import { email, expectAccessibleInBothThemes, password, signIn } from "./forecast-helpers";

/** T099: assumptions match inputs, stale-account warning appears, outlier controls when present, axe clean. */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("stale-account warning on overview and assumptions match seeded inputs", async ({ page }) => {
  await signIn(page);
  await page.goto("/forecast");

  await expect(
    page.getByText(/Cash Wallet \(Forecast\) has no reconciled statement or count in the last 35 days/),
  ).toBeVisible();

  await page.goto("/forecast/assumptions");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("What the forecast assumes");
  await expect(page.getByText("Projection", { exact: true }).first()).toBeVisible();
  await expect(page.getByText(/HDFC Savings \(Forecast\)/).first()).toBeVisible();
  await expect(page.getByText(/SBI Savings \(Forecast\)/).first()).toBeVisible();
  await expect(page.getByText(/Monthly salary/).first()).toBeVisible();

  const countOutlier = page.getByRole("button", { name: "Count it" });
  if ((await countOutlier.count()) > 0) {
    await countOutlier.first().click();
    await expect(page.getByText(/is counted/).first()).toBeVisible();
  } else {
    await expect(
      page.getByText("There is not enough spending history to estimate from yet."),
    ).toBeVisible();
  }

  await expectAccessibleInBothThemes(page);
});
