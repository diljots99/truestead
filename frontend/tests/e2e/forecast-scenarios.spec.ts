import { expect, test } from "@playwright/test";

import {
  email,
  expectAccessibleInBothThemes,
  isoDaysFromToday,
  password,
  signIn,
} from "./forecast-helpers";

/** T109: create a scenario, add an override, compare, reload, and verify base forecast is unchanged. */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("create scenario, compare against base, reload and verify base is unchanged", async ({ page }) => {
  await signIn(page);
  await page.goto("/forecast");
  const thirtyDayCard = page.locator("li", { hasText: "In 30 days" }).first();
  const baseHorizonText = await thirtyDayCard.textContent();

  await page.goto("/forecast/items");
  const itemsRes = await page.request.get("/api/v1/forecast/items?limit=50");
  expect(itemsRes.ok()).toBe(true);
  const itemsBody = (await itemsRes.json()) as {
    results: { direction: string; source_ref: string }[];
  };
  const targetRef =
    itemsBody.results.find((i) => i.direction === "out")?.source_ref ?? "obligation:rent";

  await page.goto("/forecast/scenarios");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("What-if scenarios");
  const scenarioName = "Higher rent what-if";
  await page.getByLabel("Name of the what-if").fill(scenarioName);
  const createResp = page.waitForResponse(
    (res) => res.url().endsWith("/api/v1/forecast/scenarios") && res.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Start a scenario" }).click();
  expect((await createResp).status()).toBe(201);

  await page.getByRole("link", { name: scenarioName }).first().click();
  await expect(page).toHaveURL(/\/forecast\/scenarios\/[0-9a-f-]+$/);
  await expect(page.getByText("Scenario, not a plan of record")).toBeVisible();
  await expect(page.getByText("Your base forecast has not changed.")).toBeVisible();

  await page.getByLabel("What to change").selectOption("change_amount");
  await page.getByLabel("Which one (its reference)").fill(targetRef);
  await page.getByLabel("From").fill(isoDaysFromToday(1));
  await page.getByLabel("New amount").fill("95000");
  const overrideResp = page.waitForResponse(
    (res) => res.url().includes("/overrides") && res.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Add this change" }).click();
  expect((await overrideResp).status()).toBe(201);

  await page.reload();
  await expect(page.getByRole("table", { name: "Base forecast and scenario by horizon" })).toBeVisible();
  await expectAccessibleInBothThemes(page);

  await page.goto("/forecast");
  await expect(page.locator("li", { hasText: "In 30 days" }).first()).toHaveText(baseHorizonText ?? "");
});
