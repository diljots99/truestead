import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderToString } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DensityToggle } from "@/components/layout/DensityToggle";
import { DataTable } from "@/components/ui/table/DataTable";
import { currentDensity, setDensity } from "@/lib/density";

afterEach(() => {
  delete document.documentElement.dataset.density;
  localStorage.clear();
  vi.restoreAllMocks();
});

const columns = [{ key: "a", header: "A", render: (r: { id: string }) => r.id }];

describe("density", () => {
  it("defaults to comfortable and toggles, remembering the choice", async () => {
    render(<DensityToggle />);
    expect(currentDensity()).toBe("comfortable");
    await userEvent.click(screen.getByRole("button", { name: "Switch to compact rows" }));
    expect(document.documentElement.dataset.density).toBe("compact");
    expect(localStorage.getItem("ts-density")).toBe("compact");
    await userEvent.click(screen.getByRole("button", { name: "Switch to comfortable rows" }));
    expect(currentDensity()).toBe("comfortable");
  });

  it("still applies when storage is unavailable", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("denied");
    });
    setDensity("compact");
    expect(currentDensity()).toBe("compact");
  });

  it("renders comfortable on the server, before the page setting is known", () => {
    setDensity("compact");
    expect(renderToString(<DensityToggle />)).toContain("Switch to compact rows");
  });

  it("tables follow the page density unless told otherwise", () => {
    setDensity("compact");
    const { rerender } = render(<DataTable caption="T" columns={columns} rows={[{ id: "x" }]} rowKey={(r) => r.id} />);
    expect(screen.getByText("x")).toHaveClass("min-h-9");
    rerender(<DataTable caption="T" columns={columns} rows={[{ id: "x" }]} rowKey={(r) => r.id} density="comfortable" />);
    expect(screen.getByText("x")).toHaveClass("min-h-12");
  });
});
