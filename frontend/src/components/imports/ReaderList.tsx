import { Alert } from "@/components/ui/Alert";

interface Reader {
  id?: string | null;
  kind: string;
  key: string;
  name: string;
  status: string;
  current_version?: number;
}

const KIND_WORDS: Record<string, string> = { builtin: "Built in", household: "Made for your household", mapping: "Column mapping" };
const STATUS_WORDS: Record<string, string> = { active: "Working", needs_fix: "Needs a fix", retired: "Retired" };

/** The readers in use: built in, made through your assistant, or saved column mappings. */
export function ReaderList({ readers }: { readers: Reader[] }) {
  const broken = readers.filter((r) => r.status === "needs_fix");
  return (
    <div className="space-y-4">
      {broken.length > 0 && (
        <Alert tone="warning" title={`${broken.length} reader${broken.length === 1 ? "" : "s"} missed lines on a recent statement`}>
          Ask your assistant to fix it from Settings, Assistant. Statements it could not read are waiting under Statements.
        </Alert>
      )}
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Readers</caption>
        <thead>
          <tr className="text-fg-secondary">
            <th scope="col" className="py-2 pr-3 font-medium">Reader</th>
            <th scope="col" className="py-2 pr-3 font-medium">Kind</th>
            <th scope="col" className="py-2 pr-3 font-medium">Version</th>
            <th scope="col" className="py-2 font-medium">Status</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line-subtle">
          {readers.map((r) => (
            <tr key={`${r.kind}-${r.key}`}>
              <th scope="row" className="py-2 pr-3 font-normal">{r.name}</th>
              <td className="py-2 pr-3">{KIND_WORDS[r.kind] ?? r.kind}</td>
              <td className="py-2 pr-3">{r.current_version ?? 1}</td>
              <td className="py-2">{STATUS_WORDS[r.status] ?? r.status}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
