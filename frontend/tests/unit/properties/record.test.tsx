import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { PropertyRecord } from "@/components/properties/PropertyRecord";
import {
  costKindWords,
  monthlyWords,
  payerWords,
  placeWords,
  propertyTypeWords,
  type MeterRow,
  type PropertyDetails,
  type RunningCostRow,
} from "@/lib/properties";

const details: PropertyDetails = {
  property_type: "flat",
  city: "Testville",
  locality: "Block 9",
  pin_code: "000000",
  area_sqft: "950.50",
  address_set: true,
  registry_ref_set: true,
  property_tax_ref_last4: "1234",
  possession_person_ids: [],
};

const meter: MeterRow = {
  id: "m1",
  kind: "main",
  utility: "electricity",
  unit_id: null,
  identifier: "••••6677",
  active: true,
  provider: "Test Power Board",
  office: "North circle",
  name_on_bill: "A. Example",
  tariff_category: "Domestic",
  sanctioned_load_kw: "5.000",
  connected_on: "2021-05-28",
  meter_number: "••••2345",
  previous_identifier: "••••8877",
  note: "Net meter",
};

const cost: RunningCostRow = {
  id: "c1",
  kind: "society",
  provider: "Test Association",
  reference: "••••0123",
  monthly_amount: "1500.0000",
  payer: "owner",
  active: true,
  note: "",
};

describe("record wording", () => {
  it("uses plain words", () => {
    expect(propertyTypeWords("commercial")).toBe("Shop or commercial");
    expect(propertyTypeWords("castle")).toBe("castle");
    expect(costKindWords("internet")).toBe("Internet");
    expect(payerWords("unknown")).toBe("Who pays: not known yet");
    expect(payerWords("tenant")).toBe("The tenant pays");
  });

  it("never shows an unknown amount as zero", () => {
    expect(monthlyWords(null)).toBe("Amount not known yet");
    expect(monthlyWords("1500.0000")).toContain("1,500.00");
  });

  it("builds the place line from what is recorded", () => {
    expect(placeWords({ locality: null, city: null, pin_code: null })).toBe("Not recorded");
    expect(placeWords({ locality: "A", city: "B", pin_code: "C" })).toBe("A, B, C");
  });
});

describe("PropertyRecord", () => {
  it("shows every recorded detail without revealing private values", () => {
    render(<PropertyRecord details={details} owners={[{ id: "p1", name: "Asha", percent: "50" }, { id: "p2", name: "Asha", percent: "50" }]} possession={["Asha", "Ravi"]} meters={[meter]} costs={[cost]} />);
    expect(screen.getByText("Flat")).toBeTruthy();
    expect(screen.getByText("Block 9, Testville, 000000")).toBeTruthy();
    expect(screen.getByText("950.50 sq ft")).toBeTruthy();
    expect(screen.getAllByText("Saved (kept private)").length).toBe(2);
    expect(screen.getByText("Ends in 1234")).toBeTruthy();
    expect(screen.getByText("Asha, Ravi")).toBeTruthy();
    expect(screen.getAllByText("Asha: 50%").length).toBe(2);
    expect(screen.getByText("Account ••••6677")).toBeTruthy();
    expect(screen.getByText("Test Power Board, North circle")).toBeTruthy();
    expect(screen.getByText("Net meter")).toBeTruthy();
    expect(screen.getByText("Society maintenance: Test Association")).toBeTruthy();
    expect(screen.getByText(/1,500.00 a month · You pay · Reference ••••0123/)).toBeTruthy();
  });

  it("says Not recorded for empty details and handles empty lists", () => {
    const empty: PropertyDetails = {
      ...details,
      city: null,
      locality: null,
      pin_code: null,
      area_sqft: null,
      address_set: false,
      registry_ref_set: false,
      property_tax_ref_last4: null,
    };
    render(<PropertyRecord details={empty} owners={[]} possession={[]} meters={[]} costs={[]} />);
    expect(screen.getAllByText("Not recorded").length).toBe(6);
    expect(screen.getByText("No owners recorded.")).toBeTruthy();
    expect(screen.getByText("No electricity connection recorded.")).toBeTruthy();
    expect(screen.getByText("No running costs recorded.")).toBeTruthy();
  });

  it("copes with missing details, bare connections and ended costs", () => {
    const bare: MeterRow = {
      ...meter,
      identifier: null,
      active: false,
      provider: null,
      office: null,
      name_on_bill: null,
      tariff_category: null,
      sanctioned_load_kw: null,
      connected_on: null,
      meter_number: null,
      previous_identifier: null,
      note: "",
    };
    const water: MeterRow = { ...meter, id: "m2", utility: "water" };
    const ended: RunningCostRow = { ...cost, id: "c2", kind: "other", provider: "", reference: null, monthly_amount: null, payer: "unknown", active: false };
    render(<PropertyRecord details={null} owners={[]} possession={[]} meters={[bare, water]} costs={[ended]} />);
    expect(screen.getByText("Details are not available yet.")).toBeTruthy();
    expect(screen.getByText("Account Not recorded (closed)")).toBeTruthy();
    expect(screen.getByText("Provider not recorded")).toBeTruthy();
    expect(screen.getByText("Other running cost (ended)")).toBeTruthy();
    expect(screen.getByText("Amount not known yet · Who pays: not known yet")).toBeTruthy();
  });
});
