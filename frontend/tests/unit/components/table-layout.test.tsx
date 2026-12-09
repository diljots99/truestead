import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { EmptyState } from "@/components/ui/EmptyState";
import { Breadcrumbs, FormLayout } from "@/components/ui/Layout";
import { type Column, DataTable } from "@/components/ui/table/DataTable";

interface Row {
  id: string;
  payee: string;
  amount: string;
}
const rows: Row[] = [
  { id: "a", payee: "Grocer", amount: "₹450.00" },
  { id: "b", payee: "Landlord", amount: "₹20,000.00" },
];
const columns: Column<Row>[] = [
  { key: "payee", header: "Payee", render: (r) => r.payee, sortable: true },
  { key: "amount", header: "Amount", render: (r) => r.amount, numeric: true, sortable: true },
  { key: "note", header: "Note", render: () => "-" },
];

describe("DataTable", () => {
  it("has real table semantics with a caption and column headers", () => {
    render(<DataTable caption="Entries" columns={columns} rows={rows} rowKey={(r) => r.id} />);
    const table = screen.getByRole("table", { name: "Entries" });
    expect(within(table).getAllByRole("columnheader")).toHaveLength(3);
    expect(within(table).getAllByRole("row")).toHaveLength(3);
  });

  it("sorts through header buttons and reports aria-sort", async () => {
    const onSortChange = vi.fn();
    const { rerender } = render(
      <DataTable
        caption="Entries"
        columns={columns}
        rows={rows}
        rowKey={(r) => r.id}
        sort={{ key: "payee", direction: "ascending" }}
        onSortChange={onSortChange}
      />,
    );
    expect(screen.getByRole("columnheader", { name: "Payee" })).toHaveAttribute("aria-sort", "ascending");
    expect(screen.getByRole("columnheader", { name: "Amount" })).toHaveAttribute("aria-sort", "none");
    expect(screen.getByRole("columnheader", { name: "Note" })).not.toHaveAttribute("aria-sort");
    await userEvent.click(screen.getByRole("button", { name: "Payee" }));
    expect(onSortChange).toHaveBeenLastCalledWith("payee", "descending");
    await userEvent.click(screen.getByRole("button", { name: "Amount" }));
    expect(onSortChange).toHaveBeenLastCalledWith("amount", "ascending");
    rerender(
      <DataTable
        caption="Entries"
        columns={columns}
        rows={rows}
        rowKey={(r) => r.id}
        sort={{ key: "payee", direction: "descending" }}
        onSortChange={onSortChange}
      />,
    );
    expect(screen.getByRole("columnheader", { name: "Payee" })).toHaveAttribute("aria-sort", "descending");
  });

  it("selects single rows and all rows", async () => {
    function Harness() {
      const [selected, setSelected] = useState<Set<string>>(new Set());
      return (
        <DataTable
          caption="Entries"
          columns={columns}
          rows={rows}
          rowKey={(r) => r.id}
          selected={selected}
          onSelectedChange={setSelected}
          density="compact"
        />
      );
    }
    render(<Harness />);
    await userEvent.click(screen.getByLabelText("Select row a"));
    expect(screen.getByLabelText("Select row a")).toBeChecked();
    await userEvent.click(screen.getByLabelText("Select row a"));
    expect(screen.getByLabelText("Select row a")).not.toBeChecked();
    await userEvent.click(screen.getByLabelText("Select all rows"));
    expect(screen.getByLabelText("Select row b")).toBeChecked();
    await userEvent.click(screen.getByLabelText("Select all rows"));
    expect(screen.getByLabelText("Select row b")).not.toBeChecked();
  });

  it("shows a skeleton while loading, an error with retry, and an empty state", async () => {
    const onRetry = vi.fn();
    const { rerender } = render(
      <DataTable caption="Entries" columns={columns} rows={[]} rowKey={(r) => r.id} loading />,
    );
    expect(screen.getByText("Loading Entries")).toBeInTheDocument();
    rerender(
      <DataTable
        caption="Entries"
        columns={columns}
        rows={[]}
        rowKey={(r) => r.id}
        error="We could not load entries."
        onRetry={onRetry}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalled();
    rerender(<DataTable caption="Entries" columns={columns} rows={[]} rowKey={(r) => r.id} error="Failed" />);
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
    rerender(<DataTable caption="Entries" columns={columns} rows={[]} rowKey={(r) => r.id} />);
    expect(screen.getByText("Nothing here yet")).toBeInTheDocument();
    rerender(
      <DataTable
        caption="Entries"
        columns={columns}
        rows={[]}
        rowKey={(r) => r.id}
        empty={{ title: "No entries", body: "Record one.", action: <button>Record</button> }}
      />,
    );
    expect(screen.getByText("No entries")).toBeInTheDocument();
  });

  it("pages with cursors", async () => {
    const onNext = vi.fn();
    const onPrevious = vi.fn();
    render(
      <DataTable
        caption="Entries"
        columns={columns}
        rows={rows}
        rowKey={(r) => r.id}
        pagination={{ hasPrevious: false, hasNext: true, onNext, onPrevious }}
      />,
    );
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(onNext).toHaveBeenCalled();
  });
});

describe("EmptyState", () => {
  it("shows title only", () => {
    render(<EmptyState title="No bills" />);
    expect(screen.getByRole("heading", { name: "No bills" })).toBeInTheDocument();
  });
});

describe("Breadcrumbs", () => {
  it("links earlier crumbs and marks the current page", () => {
    render(
      <Breadcrumbs
        items={[
          { label: "Home", href: "/" },
          { label: "Loans", href: "/loans" },
          { label: "Home loan" },
          { label: "Plain", href: "/x" },
        ]}
      />,
    );
    expect(screen.getByRole("link", { name: "Home" })).toHaveAttribute("href", "/");
    expect(screen.getByText("Plain")).toHaveAttribute("aria-current", "page");
    expect(screen.getByText("Home loan")).not.toHaveAttribute("aria-current");
  });
});

describe("FormLayout", () => {
  it("shows an error summary linking to the fields and takes focus", () => {
    render(
      <FormLayout
        title="Record expense"
        onSubmit={() => {}}
        actions={<button>Record expense</button>}
        errors={[
          { fieldId: "amount", message: "Enter an amount" },
          { fieldId: "payee", message: "Add a payee" },
        ]}
      >
        <input id="amount" />
      </FormLayout>,
    );
    const summary = screen.getByRole("alert");
    expect(summary).toHaveFocus();
    expect(within(summary).getByText("There are 2 problems to fix")).toBeInTheDocument();
    expect(within(summary).getByRole("link", { name: "Enter an amount" })).toHaveAttribute("href", "#amount");
  });

  it("uses the singular for one problem and has no summary without errors", () => {
    const { rerender } = render(
      <FormLayout title="F" onSubmit={() => {}} actions={null} errors={[{ fieldId: "a", message: "Bad" }]}>
        x
      </FormLayout>,
    );
    expect(screen.getByText("There is 1 problem to fix")).toBeInTheDocument();
    rerender(
      <FormLayout title="F" onSubmit={() => {}} actions={null}>
        x
      </FormLayout>,
    );
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("DataTable wide layout", () => {
  it("keeps columns side by side in a scroll frame with a sticky header, a footer and row classes", () => {
    const wide: Column<Row>[] = [
      { key: "payee", header: "Payee", render: (r) => r.payee, sticky: true },
      { key: "amount", header: "Amount", render: (r) => r.amount, numeric: true },
    ];
    render(
      <DataTable
        caption="Wide"
        layout="scroll"
        columns={wide}
        rows={rows}
        rowKey={(r) => r.id}
        footer={
          <tr>
            <th scope="row">Total</th>
            <td>₹20,450.00</td>
          </tr>
        }
        rowClassName={(r) => (r.id === "a" ? "marked-row" : undefined)}
      />,
    );
    const table = screen.getByRole("table", { name: "Wide" });
    expect(table.className).not.toContain("max-md:block");
    expect(within(table).getByRole("columnheader", { name: "Payee" }).className).toContain("sticky");
    expect(within(table).getByText("Grocer").closest("tr")).toHaveClass("marked-row");
    expect(within(table).getByText("Grocer").className).toContain("sticky");
    expect(within(table).getByRole("rowheader", { name: "Total" })).toBeInTheDocument();
  });

  it("ignores a footer in the stacked layout", () => {
    render(
      <DataTable
        caption="Stacked"
        columns={columns}
        rows={rows}
        rowKey={(r) => r.id}
        footer={
          <tr>
            <th>Nope</th>
          </tr>
        }
      />,
    );
    expect(screen.queryByText("Nope")).toBeNull();
  });
});
