import { Money } from "@/components/Money";
import { type Statement, cellMoney } from "@/lib/reports";

const INDENT = ["pl-3", "pl-6", "pl-9", "pl-12"];

/** A statement as a table: sections, indented lines, subtotals and totals. Unknown figures say
 * "Unknown", and a line held by someone else says so. */
export function StatementTable({
  statement,
  onDrill,
}: {
  statement: Statement;
  onDrill?: (drill: Record<string, unknown>) => void;
}) {
  const heads = statement.columns.map((c) => c.label);
  return (
    <section className="space-y-3">
      <h2 className="font-serif text-2xl font-semibold">{statement.title}</h2>
      <div className="overflow-x-auto rounded-card border border-line-subtle bg-surface">
        <table className="w-full text-sm">
          <caption className="sr-only">{statement.title}</caption>
          <thead>
            <tr className="border-b border-line-subtle text-left">
              <th scope="col" className="px-3 py-2 font-medium">
                Item
              </th>
              {heads.map((h) => (
                <th key={h} scope="col" className="px-3 py-2 text-right font-medium">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          {statement.sections.map((section) => (
            <tbody key={section.key} className="border-b border-line-subtle">
              <tr>
                <th scope="rowgroup" colSpan={heads.length + 1} className="px-3 pb-1 pt-3 text-left">
                  {section.label}
                </th>
              </tr>
              {section.lines.map((line) => (
                <tr key={line.key}>
                  <th
                    scope="row"
                    className={`py-1 pr-3 text-left font-normal ${INDENT[Math.min(line.level, 3)]}`}
                  >
                    {line.drill && onDrill ? (
                      <button
                        type="button"
                        className="underline"
                        onClick={() => onDrill(line.drill as Record<string, unknown>)}
                      >
                        {line.label}
                      </button>
                    ) : (
                      line.label
                    )}
                    {line.held_by_other ? (
                      <span className="text-fg-secondary"> (held by someone else)</span>
                    ) : null}
                    {line.note ? <span className="block text-xs text-fg-secondary">{line.note}</span> : null}
                  </th>
                  {line.values.map((v, i) => (
                    <td key={heads[i]} className="px-3 py-1 text-right">
                      <Money value={cellMoney(v)} />
                    </td>
                  ))}
                </tr>
              ))}
              <tr className="font-medium">
                <th scope="row" className="px-3 py-1 text-left">
                  Subtotal
                </th>
                {section.subtotal.map((v, i) => (
                  <td key={heads[i]} className="px-3 py-1 text-right">
                    <Money value={cellMoney(v)} />
                  </td>
                ))}
              </tr>
            </tbody>
          ))}
          <tfoot>
            {Object.entries(statement.totals).map(([key, values]) => (
              <tr key={key} className="font-semibold">
                <th scope="row" className="px-3 py-2 text-left">
                  {key.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase())}
                </th>
                {values.map((v, i) => (
                  <td key={heads[i]} className="px-3 py-2 text-right">
                    <Money value={cellMoney(v)} />
                  </td>
                ))}
              </tr>
            ))}
          </tfoot>
        </table>
      </div>
      {statement.notes.length > 0 ? (
        <ul className="space-y-1 text-sm text-fg-secondary">
          {statement.notes.map((n) => (
            <li key={n.code + n.text}>
              {n.severity === "warning" ? "Check this: " : "Note: "}
              {n.text}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
