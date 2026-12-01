import { formatMoney } from "@/lib/format/money";

/** Plain words for each reason a pair of entries was proposed as one transfer (FR-021). */
export function reasonText(reason: { code: string; value?: string | null }): string {
  const value = reason.value ?? "";
  switch (reason.code) {
    case "same_amount":
      return "Same amount";
    case "fee_difference":
      return `${formatMoney({ amount: value, currency: "INR" }).text} less arrived, which may be a bank fee`;
    case "days_apart":
      return value === "0" ? "Same day" : value === "1" ? "1 day apart" : `${value} days apart`;
    case "same_reference":
      return `Both mention the payment reference ${value}`;
    case "narration_match":
      return `A note names the other account (${value})`;
    case "sole_candidate":
      return "The only match on both sides";
    default:
      return reason.code.replace(/_/g, " ");
  }
}

export const CHOICES: { value: string; label: string; needs: "category" | "person"; sent: boolean }[] = [
  { value: "gift_given", label: "A gift I gave", needs: "category", sent: true },
  { value: "expense", label: "Spending", needs: "category", sent: true },
  { value: "loan_given", label: "A loan I gave", needs: "person", sent: true },
  { value: "gift_received", label: "A gift I received", needs: "category", sent: false },
  { value: "income", label: "Income", needs: "category", sent: false },
  { value: "loan_received", label: "A loan I took", needs: "person", sent: false },
];
