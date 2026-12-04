import { RefreshButton } from "@/components/forecast/RefreshButton";
import { Alert } from "@/components/ui/Alert";

/** Shown when the forecast could not be read: not made yet, or not reachable. */
export function NoForecast() {
  return (
    <div className="space-y-3">
      <Alert tone="info" title="There is no forecast to show yet">
        It is made once your accounts have balances, and again after anything changes. You can ask for one now
        if you are the owner of this household.
      </Alert>
      <RefreshButton />
    </div>
  );
}
