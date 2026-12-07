import { describe, expect, it } from "vitest";

import { areaLabel, inr, policyTypeLabel, statusTone } from "@/lib/insurance";

describe("insurance helpers", () => {
  it("names policy types in plain words and falls back for unknown ones", () => {
    expect(policyTypeLabel("health_floater")).toBe("Health (family floater)");
    expect(policyTypeLabel("pet_cover")).toBe("pet cover");
  });

  it("keeps unknown money unknown", () => {
    expect(inr("1000.00")).toEqual({ amount: "1000.00", currency: "INR" });
    expect(inr(null)).toBeNull();
    expect(inr("")).toBeNull();
  });

  it("picks a tone for each kind of status", () => {
    expect(statusTone("active")).toBe("success");
    expect(statusTone("lapsed")).toBe("danger");
    expect(statusTone("in_grace")).toBe("warning");
    expect(statusTone("overdue")).toBe("warning");
    expect(statusTone("upcoming")).toBe("info");
  });

  it("labels the parts of a policy that can be shared", () => {
    expect(areaLabel("nominees")).toBe("Nominees");
    expect(areaLabel("other")).toBe("other");
  });
});
