import { BalanceSheetView } from "@/components/networth/BalanceSheetView";
import { UnknownPanel } from "@/components/networth/UnknownPanel";
import { Alert } from "@/components/ui/Alert";
import { ProtoCard } from "@/components/ui/Page";
import type { BalanceSheet } from "@/lib/networth";

/** Under the net worth charts on /net-worth: everything owned and owed, line by line. */
export function NetWorthBreakdown({ sheet }: { sheet: BalanceSheet | null }) {
  if (!sheet) {
    return (
      <Alert tone="danger" title="Couldn't load the balance sheet">
        Try again in a moment.
      </Alert>
    );
  }
  return (
    <>
      <ProtoCard title="What you own and what you owe">
        <BalanceSheetView sheet={sheet} />
      </ProtoCard>
      <UnknownPanel items={sheet.unknown_items} />
    </>
  );
}
