import { test } from "@playwright/test";

import { email, expectAccessibleInBothThemes, password, signIn } from "../documents-helpers";

/** Skip unless a development household is available (see seed_dev_household and load_f05_fixtures). */
export function needsStack() {
  test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");
}

export { expectAccessibleInBothThemes, signIn };
