import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ notFound: () => { throw new Error("NEXT_NOT_FOUND"); } }));

import { Gallery } from "@/components/gallery/Gallery";

describe("design system gallery", () => {
  it("renders every section", () => {
    render(<Gallery />);
    for (const title of ["Buttons", "Fields", "Money and proof", "Feedback", "Table", "Assistant patterns"]) {
      expect(screen.getByRole("heading", { level: 2, name: title })).toBeInTheDocument();
    }
    expect(screen.getByRole("log")).toBeInTheDocument();
  });
});
