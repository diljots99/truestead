import type { ObligationItem, UpcomingItem } from "@/lib/obligations";
import { obligationsGetAll } from "@/lib/obligationsApi";

const SETTLED = new Set(["paid", "paid_in_advance", "skipped", "waived", "cancelled"]);

/** Bills that can be paid from here: an amount is known, something is left, and no other section owns it. */
export async function openBills(): Promise<UpcomingItem[] | null> {
  const [items, obligations] = await Promise.all([
    obligationsGetAll<UpcomingItem>("/upcoming", { horizon_days: "365" }),
    obligationsGetAll<ObligationItem>("/obligations"),
  ]);
  if (!items || !obligations) return null;
  const mine = new Set(obligations.filter((o) => !o.owned_by_other_feature).map((o) => o.id));
  return items.filter((i) => i.amount && !SETTLED.has(i.status) && mine.has(i.obligation_id));
}
