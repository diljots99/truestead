import { expect, test } from "@playwright/test";

import { email, password } from "./documents-helpers";
import { signIn } from "./forecast-helpers";

/**
 * T019: visual regression of the component gallery in light, dark and compact. Baselines are
 * created on the first run in CI (`--update-snapshots`) and reviewed in the PR.
 */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

for (const scheme of ["light", "dark"] as const) {
  for (const density of ["comfortable", "compact"] as const) {
    test(`gallery looks the same: ${scheme}, ${density}`, async ({ page }) => {
      await signIn(page);
      await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
      await page.goto("/design-system");
      await page.evaluate((d) => {
        document.documentElement.dataset.density = d;
      }, density);
      await expect(page.getByRole("heading", { level: 1, name: "Design system gallery" })).toBeVisible();
      await expect(page).toHaveScreenshot(`gallery-${scheme}-${density}.png`, { fullPage: true, maxDiffPixelRatio: 0.01 });
    });
  }
}
