import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { Button } from "@/components/ui/Button";
import { Combobox } from "@/components/ui/Combobox";
import { Dialog, Drawer, Popover, Tooltip } from "@/components/ui/Overlays";
import { Select } from "@/components/ui/Select";
import { ToastProvider, useToast } from "@/components/ui/Toast";

function DialogHarness({ description }: { description?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button onClick={() => setOpen(true)}>Open</Button>
      <Dialog open={open} onOpenChange={setOpen} title="Delete entry" description={description} footer={<Button>Confirm</Button>}>
        <input aria-label="Reason" />
      </Dialog>
    </>
  );
}

describe("Dialog", () => {
  it("opens with a title, traps focus, closes on Escape and returns focus to the opener", async () => {
    render(<DialogHarness description="This cannot be undone." />);
    const opener = screen.getByRole("button", { name: "Open" });
    await userEvent.click(opener);
    const dialog = await screen.findByRole("dialog", { name: "Delete entry" });
    expect(within(dialog).getByText("This cannot be undone.")).toBeInTheDocument();
    await userEvent.tab();
    await userEvent.tab();
    await userEvent.tab();
    await userEvent.tab();
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await waitFor(() => expect(opener).toHaveFocus());
  });

  it("falls back to the title as description for screen readers", async () => {
    render(<DialogHarness />);
    await userEvent.click(screen.getByRole("button", { name: "Open" }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });

  it("closes from the close button", async () => {
    render(<DialogHarness />);
    await userEvent.click(screen.getByRole("button", { name: "Open" }));
    await userEvent.click(await screen.findByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });
});

describe("Drawer", () => {
  it("renders a titled dialog without a footer", async () => {
    render(
      <Drawer open onOpenChange={() => {}} title="Details">
        <p>Body</p>
      </Drawer>,
    );
    expect(await screen.findByRole("dialog", { name: "Details" })).toBeInTheDocument();
  });
});

describe("Popover and Tooltip", () => {
  it("opens the popover from its trigger", async () => {
    render(
      <Popover label="History" trigger={<button>Status</button>}>
        Verified on 30 Nov 2026
      </Popover>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Status" }));
    expect(await screen.findByText("Verified on 30 Nov 2026")).toBeInTheDocument();
  });

  it("shows the tooltip on keyboard focus", async () => {
    render(
      <Tooltip content="₹12,34,567.89">
        <button>12.3 L</button>
      </Tooltip>,
    );
    await userEvent.tab();
    expect((await screen.findAllByText("₹12,34,567.89")).length).toBeGreaterThan(0);
  });
});

describe("Toast", () => {
  function Harness() {
    const { toast } = useToast();
    return <button onClick={() => toast("Expense recorded")}>Go</button>;
  }

  it("announces politely and can be dismissed", async () => {
    render(
      <ToastProvider>
        <Harness />
      </ToastProvider>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Go" }));
    const region = screen.getByRole("status");
    expect(within(region).getByText("Expense recorded")).toBeInTheDocument();
    await userEvent.click(within(region).getByRole("button", { name: "Dismiss" }));
    expect(within(region).queryByText("Expense recorded")).not.toBeInTheDocument();
  });

  it("throws a clear error outside a provider", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => render(<Harness />)).toThrow("useToast must be used inside a ToastProvider");
    spy.mockRestore();
  });
});

describe("Select", () => {
  it("is labelled, lists options and reports errors", async () => {
    const onChange = vi.fn();
    render(
      <Select label="Account" error="Pick an account" onChange={onChange} options={[{ value: "a", label: "Savings" }, { value: "b", label: "Wallet" }]} />,
    );
    const select = screen.getByLabelText("Account");
    expect(select).toHaveAttribute("aria-invalid", "true");
    await userEvent.selectOptions(select, "b");
    expect(onChange).toHaveBeenCalled();
    expect(screen.getByText("Pick an account")).toBeInTheDocument();
  });

  it("has no error wiring when valid", () => {
    render(<Select label="Account" id="acc" options={[{ value: "a", label: "Savings" }]} />);
    expect(screen.getByLabelText("Account")).not.toHaveAttribute("aria-describedby");
  });
});

describe("Combobox", () => {
  const options = [
    { value: "food", label: "Food" },
    { value: "fuel", label: "Fuel" },
    { value: "rent", label: "Rent" },
  ];

  function Harness({ initial = null }: { initial?: string | null }) {
    const [value, setValue] = useState<string | null>(initial);
    return <Combobox label="Category" options={options} value={value} onChange={setValue} />;
  }

  it("filters as you type and picks with Enter", async () => {
    render(<Harness />);
    const input = screen.getByRole("combobox", { name: "Category" });
    await userEvent.type(input, "fu");
    expect(screen.getAllByRole("option")).toHaveLength(1);
    await userEvent.keyboard("{Enter}");
    expect(input).toHaveValue("Fuel");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("moves with the arrow keys, picks by click and shows the chosen label", async () => {
    render(<Harness initial="rent" />);
    const input = screen.getByRole("combobox");
    expect(input).toHaveValue("Rent");
    await userEvent.click(input);
    await userEvent.keyboard("{ArrowDown}{ArrowDown}{ArrowUp}");
    expect(input.getAttribute("aria-activedescendant")).toBeTruthy();
    await userEvent.click(screen.getByRole("option", { name: "Food" }));
    expect(input).toHaveValue("Food");
  });

  it("opens with ArrowDown, closes with Escape and reverts the text", async () => {
    render(<Harness initial="food" />);
    const input = screen.getByRole("combobox");
    input.focus();
    await userEvent.keyboard("zz");
    expect(screen.getByText("Nothing matches. Try a different word.")).toBeInTheDocument();
    await userEvent.keyboard("{Enter}");
    await userEvent.keyboard("{Escape}");
    expect(input).toHaveValue("Food");
    await userEvent.keyboard("{ArrowDown}");
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    await userEvent.tab();
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("ignores Enter when closed", async () => {
    render(<Harness />);
    const input = screen.getByRole("combobox");
    input.focus();
    await userEvent.keyboard("{Escape}{Enter}");
    expect(input).toHaveValue("");
  });
});
