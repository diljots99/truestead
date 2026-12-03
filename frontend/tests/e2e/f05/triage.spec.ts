import { expect, test } from "@playwright/test";

import { expectAccessibleInBothThemes, needsStack, signIn } from "./helpers";

needsStack();

/** SC-003, SC-004: a timed keyboard pass over a queue of lines, with axe in light and dark mode. */
test("work through the review queue from the keyboard", async ({ page }) => {
  await signIn(page);
  await page.goto("/triage");
  await expectAccessibleInBothThemes(page);
  const started = Date.now();
  let decided = 0;
  for (let i = 0; i < 100; i++) {
    const card = page.getByRole("region").first();
    if (!(await card.isVisible())) break;
    await card.focus();
    const accept = page.getByRole("button", { name: "Accept suggestion" });
    await page.keyboard.press((await accept.count()) > 0 ? "Enter" : "s");
    decided++;
  }
  expect(decided).toBeGreaterThan(0);
  expect((Date.now() - started) / decided).toBeLessThan(3000);
});
