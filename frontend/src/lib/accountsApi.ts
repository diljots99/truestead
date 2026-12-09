import "server-only";

import { serverApi } from "@/lib/bff";

/** What the transactions table needs about a financial account, for pages that are not the account page. */
export async function transactionsTableFor(accountId: string) {
  const api = await serverApi();
  const { data } = await api.GET("/financial-accounts/{accountId}", { params: { path: { accountId } } });
  if (!data) return null;
  return {
    accountId,
    ledgerAccountId: data.ledger_account_id,
    owing: data.type === "credit_card" || data.type === "loan",
  };
}
