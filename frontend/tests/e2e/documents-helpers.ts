import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

export const email = process.env.E2E_OWNER_EMAIL;
export const password = process.env.E2E_OWNER_PASSWORD;

/** Sign in through the allauth pages served on the same origin. */
export async function signIn(page: Page) {
  await page.goto("/accounts/login/?next=/");
  await page.getByLabel(/email/i).fill(email ?? "");
  await page.getByLabel(/password/i).fill(password ?? "");
  await page.getByRole("button", { name: /sign in/i }).click();
}

/** The page has no automatically detectable accessibility violations, in light and dark mode. */
export async function expectAccessibleInBothThemes(page: Page) {
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    const results = await new AxeBuilder({ page }).analyze();
    expect(results.violations, `${scheme} mode`).toEqual([]);
  }
}

/** A small synthetic text file in memory: no real data. */
export function textFile(name: string, body: string) {
  return { name, mimeType: "text/plain", buffer: Buffer.from(body, "utf-8") };
}
