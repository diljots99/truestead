import { DebtsScreen } from "@/components/loans/DebtScreens";
import { PrepayForm } from "@/components/loans/LoanForms";
import type { CardSummaryView } from "@/lib/cards";
import { cardsGet } from "@/lib/cardsApi";
import type { LoanTotals, LoanView, ScheduleViewData, TermView } from "@/lib/loans";

/** The prototype's debts screen for the new design, with the chosen loan (or the first) worked out below. */
export async function Debts({ loans, selectedId }: { loans: LoanView[]; selectedId?: string }) {
  const selected = loans.find((l) => l.id === selectedId) ?? loans[0] ?? null;
  const [totals, cards, terms, schedule] = await Promise.all([
    cardsGet<LoanTotals>("/loans/totals"),
    cardsGet<{ results: CardSummaryView[] }>("/cards"),
    Promise.all(loans.map(async (l) => [l.id, (await cardsGet<{ results: TermView[] }>(`/loans/${l.id}/terms`))?.results ?? []] as const)),
    selected ? cardsGet<ScheduleViewData>(`/loans/${selected.id}/schedule`) : Promise.resolve(null),
  ]);
  return (
    <DebtsScreen
      loans={loans}
      totals={totals}
      cards={cards?.results ?? []}
      terms={Object.fromEntries(terms)}
      selected={selected}
      schedule={schedule}
      prepay={selected ? <PrepayForm key={selected.id} loanId={selected.id} /> : null}
    />
  );
}
