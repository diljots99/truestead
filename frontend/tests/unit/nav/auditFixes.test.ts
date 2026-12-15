import { describe, expect, it } from "vitest";

import { causeWords } from "@/lib/networth";

describe("UX-008 plain labels", () => {
  it("never shows the raw retirement keys", () => {
    for (const key of ["epf_employee", "epf_employer", "nps_employee", "nps_employer", "eps_employer"]) {
      const words = causeWords(key);
      expect(words).not.toContain("_");
      expect(words).toMatch(/contribution$/);
    }
  });
});
