import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test } from "@playwright/test";

import { email, expectAccessibleInBothThemes, password, signIn } from "./forecast-helpers";

/** T120: empty accuracy state below 8 comparisons, then figures after replay_forecast_history, axe clean. */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("accuracy shows empty state before replay and figures afterwards", async ({ page }) => {
  await signIn(page);
  await page.goto("/forecast/accuracy");

  await expect(page.getByRole("heading", { level: 1 })).toHaveText("How accurate the forecast has been");
  await expect(page.getByText(/Not enough history yet/)).toBeVisible();
  await expect(page.getByText(/Figures appear after eight comparisons/)).toBeVisible();
  await expectAccessibleInBothThemes(page);

  const backendDir = path.resolve(process.cwd(), "..", "backend");
  execFileSync("uv", ["run", "--offline", "python", "manage.py", "replay_forecast_history", "--weeks", "14"], {
    cwd: backendDir,
    stdio: "inherit",
  });

  await page.reload();
  await expect(page.getByText("Typical miss")).toBeVisible();
  await expect(page.getByText("Landed inside the range")).toBeVisible();
  await expect(page.getByText("Comparisons so far")).toBeVisible();
  await expect(page.getByRole("table", { name: "Past forecasts and what happened" })).toBeVisible();
  await expectAccessibleInBothThemes(page);
});
