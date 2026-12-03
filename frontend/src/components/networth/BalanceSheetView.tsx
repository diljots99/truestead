import { Money } from "@/components/Money";
import { StatusMixBar } from "@/components/networth/StatusMixBar";
import { type BalanceSheet, type Line, dateWords } from "@/lib/networth";

const DEPTH = ["pl-0", "pl-6", "pl-12"];

function LineRow({ line, depth }: { line: Line; depth: number }) {
  return (
    <>
      <tr>
        <th scope="row" className={`font-normal ${DEPTH[Math.min(depth, 2)]}`}>
          {line.label}
          {line.unknown_count > 0 ? (
            <span className="block text-xs text-fg-secondary">
              {line.unknown_count} {line.unknown_count === 1 ? "item" : "items"} not counted
            </span>
          ) : null}
          {line.oldest_valuation_date ? (
            <span className="block text-xs text-fg-secondary">
              Valued {dateWords(line.oldest_valuation_date)}
              {line.newest_valuation_date && line.newest_valuation_date !== line.oldest_valuation_date
                ? ` to ${dateWords(line.newest_valuation_date)}`
                : ""}
            </span>
          ) : null}
        </th>
        <td className="text-right">
          <Money value={line.amount} />
        </td>
        <td className="text-right">{line.cost ? <Money value={line.cost} /> : ""}</td>
      </tr>
      {line.children.map((c) => (
        <LineRow key={c.key} line={c} depth={depth + 1} />
      ))}
    </>
  );
}

function Side({
  title,
  lines,
  total,
  split,
}: {
  title: string;
  lines: Line[];
  total: Line["amount"];
  split: Parameters<typeof StatusMixBar>[0]["split"];
}) {
  return (
    <section aria-label={title} className="space-y-3">
      <h2 className="font-medium">{title}</h2>
      {lines.length === 0 ? (
        <p className="text-sm text-fg-secondary">Nothing recorded here yet.</p>
      ) : (
        <table className="w-full text-left text-sm">
          <caption className="sr-only">{title}</caption>
          <thead>
            <tr>
              <th scope="col">Kind</th>
              <th scope="col" className="text-right">
                Value
              </th>
              <th scope="col" className="text-right">
                Cost
              </th>
            </tr>
          </thead>
          <tbody>
            {lines.map((l) => (
              <LineRow key={l.key} line={l} depth={0} />
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">Total</th>
              <td className="text-right">
                <Money value={total} />
              </td>
              <td />
            </tr>
          </tfoot>
        </table>
      )}
      <StatusMixBar split={split} />
    </section>
  );
}

/** Everything owned and everything owed, line by line, each with how sure we are of it. */
export function BalanceSheetView({ sheet }: { sheet: BalanceSheet }) {
  return (
    <div className="grid gap-8 lg:grid-cols-2">
      <Side
        title="What you own"
        lines={sheet.asset_lines}
        total={sheet.assets_total}
        split={sheet.assets_status_split}
      />
      <Side
        title="Money you owe"
        lines={sheet.liability_lines}
        total={sheet.liabilities_total}
        split={sheet.liabilities_status_split}
      />
    </div>
  );
}
