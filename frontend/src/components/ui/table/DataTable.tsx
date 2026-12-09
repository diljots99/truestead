"use client";

import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/cn";
import { useDensity } from "@/lib/density";

import { EmptyState } from "../EmptyState";
import { Skeleton } from "../Skeleton";

export type SortDirection = "ascending" | "descending";

export interface Column<Row> {
  key: string;
  header: string;
  render: (row: Row) => ReactNode;
  /** Right-align figures so decimals line up. */
  numeric?: boolean;
  sortable?: boolean;
  /** Wide layout only: keep this column in view while the table scrolls sideways. */
  sticky?: boolean;
}

export interface DataTableProps<Row> {
  caption: string;
  columns: Column<Row>[];
  rows: Row[];
  rowKey: (row: Row) => string;
  /** Defaults to the user's page-wide density setting. */
  density?: "comfortable" | "compact";
  sort?: { key: string; direction: SortDirection };
  onSortChange?: (key: string, direction: SortDirection) => void;
  /** Row selection: keys of selected rows and a change handler. Adds a checkbox column. */
  selected?: ReadonlySet<string>;
  onSelectedChange?: (keys: Set<string>) => void;
  loading?: boolean;
  /** An error message in plain words; the table shows it with a retry button. */
  error?: string;
  onRetry?: () => void;
  empty?: { title: string; body?: string; action?: ReactNode };
  /** Cursor pagination: the API gives next and previous cursors, never page numbers. */
  /**
   * "stack" (default) turns each row into labelled lines on a phone. "scroll" keeps the columns and
   * scrolls the table in both directions inside its own frame, with the header kept in view: for
   * wide reports such as the general ledger, where the columns must stay side by side.
   */
  layout?: "stack" | "scroll";
  /** Extra rows after the body (totals). Wide layout only; render `<tr>` rows. */
  footer?: ReactNode;
  /** Extra classes for a body row, for example to mark where a group starts. */
  rowClassName?: (row: Row) => string | undefined;
  pagination?: { hasPrevious: boolean; hasNext: boolean; onPrevious: () => void; onNext: () => void };
}

/**
 * Data table with real table semantics. Sortable headers are buttons with aria-sort; selection adds
 * checkboxes; on a phone each row stacks into labelled lines (no horizontal scroll). Loading, error
 * and empty states are built in (design-system/components.md "Table").
 */
export function DataTable<Row>({
  caption,
  columns,
  rows,
  rowKey,
  density,
  sort,
  onSortChange,
  selected,
  onSelectedChange,
  loading,
  error,
  onRetry,
  empty,
  layout = "stack",
  footer,
  rowClassName,
  pagination,
}: DataTableProps<Row>) {
  const pageDensity = useDensity();
  if (loading) return <Skeleton label={`Loading ${caption}`} rows={5} />;
  if (error) {
    return (
      <div
        role="alert"
        className="grid gap-3 rounded-card border border-danger-border bg-danger-bg p-4 text-danger-fg"
      >
        <p>{error}</p>
        {onRetry ? (
          <div>
            <Button variant="secondary" onClick={onRetry}>
              Try again
            </Button>
          </div>
        ) : null}
      </div>
    );
  }
  if (rows.length === 0) {
    return (
      <EmptyState title={empty?.title ?? "Nothing here yet"} body={empty?.body} action={empty?.action} />
    );
  }

  const selectable = Boolean(selected && onSelectedChange);
  const allSelected = selectable && rows.every((row) => selected!.has(rowKey(row)));
  const wide = layout === "scroll";
  const rowPad = (density ?? pageDensity) === "compact" ? "min-h-9 py-1" : "min-h-12 py-2";

  function toggleAll() {
    onSelectedChange!(allSelected ? new Set() : new Set(rows.map(rowKey)));
  }
  function toggleOne(key: string) {
    const next = new Set(selected);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    onSelectedChange!(next);
  }

  return (
    <div className="grid gap-3">
      <div className={cn(wide && "max-h-[70vh] overflow-auto rounded-card border border-line-subtle")}>
        <table className={cn("w-full border-collapse text-sm", wide ? "whitespace-nowrap" : "max-md:block")}>
          <caption className="sr-only">{caption}</caption>
          <thead className={cn("bg-surface-sunken", wide ? "sticky top-0 z-10" : "max-md:sr-only")}>
            <tr>
              {selectable ? (
                <th scope="col" className="w-10 px-3 text-left">
                  <input
                    type="checkbox"
                    aria-label="Select all rows"
                    checked={allSelected}
                    onChange={toggleAll}
                    className="size-4"
                  />
                </th>
              ) : null}
              {columns.map((column) => {
                const active = sort?.key === column.key ? sort.direction : undefined;
                return (
                  <th
                    key={column.key}
                    scope="col"
                    aria-sort={column.sortable ? (active ?? "none") : undefined}
                    className={cn(
                      "px-3 py-2 font-medium text-fg-secondary",
                      column.numeric ? "text-right" : "text-left",
                      wide && column.sticky && "sticky left-0 z-20 bg-surface-sunken",
                    )}
                  >
                    {column.sortable ? (
                      <button
                        type="button"
                        className="inline-flex items-center gap-1 rounded-tag hover:text-fg-primary"
                        onClick={() =>
                          onSortChange?.(column.key, active === "ascending" ? "descending" : "ascending")
                        }
                      >
                        {column.header}
                        {active === "ascending" ? (
                          <ArrowUp aria-hidden="true" className="size-3.5" />
                        ) : active === "descending" ? (
                          <ArrowDown aria-hidden="true" className="size-3.5" />
                        ) : (
                          <ChevronsUpDown aria-hidden="true" className="size-3.5" />
                        )}
                      </button>
                    ) : (
                      column.header
                    )}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody className={cn(!wide && "max-md:block")}>
            {rows.map((row) => {
              const key = rowKey(row);
              const isSelected = selected?.has(key) ?? false;
              return (
                <tr
                  key={key}
                  aria-selected={selectable ? isSelected : undefined}
                  className={cn(
                    "border-b border-line-subtle hover:bg-hover",
                    !wide && "max-md:mb-2 max-md:block max-md:rounded-card max-md:border max-md:p-3",
                    isSelected && "bg-selected",
                    rowClassName?.(row),
                  )}
                >
                  {selectable ? (
                    <td className={cn("px-3 max-md:block", rowPad)}>
                      <input
                        type="checkbox"
                        aria-label={`Select row ${key}`}
                        checked={isSelected}
                        onChange={() => toggleOne(key)}
                        className="size-4"
                      />
                    </td>
                  ) : null}
                  {columns.map((column) => (
                    <td
                      key={column.key}
                      data-label={column.header}
                      className={cn(
                        "px-3",
                        !wide &&
                          "max-md:flex max-md:justify-between max-md:gap-3 max-md:before:font-medium max-md:before:text-fg-secondary max-md:before:content-[attr(data-label)]",
                        rowPad,
                        column.numeric && "tabular text-right",
                        wide && column.sticky && "sticky left-0 bg-surface",
                      )}
                    >
                      {column.render(row)}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
          {wide && footer ? (
            <tfoot className="sticky bottom-0 bg-surface-sunken font-medium">{footer}</tfoot>
          ) : null}
        </table>
      </div>
      {pagination ? (
        <nav aria-label="Pagination" className="flex justify-end gap-2">
          <Button variant="secondary" disabled={!pagination.hasPrevious} onClick={pagination.onPrevious}>
            Previous
          </Button>
          <Button variant="secondary" disabled={!pagination.hasNext} onClick={pagination.onNext}>
            Next
          </Button>
        </nav>
      ) : null}
    </div>
  );
}
