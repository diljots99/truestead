import { Money } from "@/components/Money";
import { ProtoTable } from "@/components/ui/Page";

interface Row {
  account_id?: string;
  account_name?: string;
  type?: string;
  debit?: { amount: string; currency: string };
  credit?: { amount: string; currency: string };
}
interface Total {
  currency?: string;
  debit?: string;
  credit?: string;
}

const isZero = (m?: { amount: string }) => !m || /^-?0*(\.0*)?$/.test(m.amount);

/** The prototype's Trial balance: Account, Debit, Credit, then one Total row per currency. */
export function TrialBalanceScreen({ rows, totals }: { rows: Row[]; totals: Total[] }) {
  return (
    <ProtoTable
      caption="Trial balance"
      columns={[{ h: "Account" }, { h: "Debit", num: true }, { h: "Credit", num: true }]}
      empty="Nothing recorded yet. Record your first entry to see it here."
      rows={[
        ...rows.map((r) => [
          r.account_name ?? "",
          isZero(r.debit) ? "" : <Money key="d" value={r.debit!} />,
          isZero(r.credit) ? "" : <Money key="c" value={r.credit!} />,
        ]),
        ...(rows.length === 0
          ? []
          : totals.map((t) => [
              <b key="t">Total ({t.currency})</b>,
              <b key="d"><Money value={{ amount: t.debit ?? "0", currency: t.currency ?? "INR" }} /></b>,
              <b key="c"><Money value={{ amount: t.credit ?? "0", currency: t.currency ?? "INR" }} /></b>,
            ])),
      ]}
    />
  );
}
