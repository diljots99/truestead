import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { BackLink, SubTabs } from "@/components/ui/Page";

describe("SubTabs", () => {
  it("marks the current section and links the others", () => {
    render(
      <SubTabs
        label="Tenancy sections"
        current="rent"
        tabs={[
          { id: "summary", label: "Summary", href: "/t" },
          { id: "rent", label: "Rent ledger", href: "/t?tab=rent" },
        ]}
      />,
    );
    expect(screen.getByRole("navigation", { name: "Tenancy sections" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Rent ledger" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Summary" })).not.toHaveAttribute("aria-current");
  });
});

describe("BackLink", () => {
  it("links back", () => {
    render(<BackLink href="/property/tenants">← Tenants</BackLink>);
    expect(screen.getByRole("link", { name: "← Tenants" })).toHaveAttribute("href", "/property/tenants");
  });
});
