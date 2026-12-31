import { AddStaffOrVendor } from "@/components/properties/AddStaffOrVendor";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { PageHeader, ProtoTable, StatusChip } from "@/components/ui/Page";
import { serverGet } from "@/lib/bff";
import { inr } from "@/lib/properties";

interface Staff {
  id: string;
  name: string;
  role: string;
  status: string;
  pay_amount: string;
}
interface Vendor {
  id: string;
  name: string;
  services: string[];
}

const statusWords = (s: string) => (s === "active" ? "Active" : s === "inactive" ? "Not active" : s);

/** The prototype's Staff and vendors list: one table of people you pay, staff first, then vendors. */
export async function StaffScreen() {
  const [staff, vendors] = await Promise.all([serverGet<{ items: Staff[] }>("/staff"), serverGet<{ items: Vendor[] }>("/vendors")]);
  if (!staff || !vendors) {
    return (
      <Alert tone="danger" title="Couldn't load this list">
        Try again in a moment.
      </Alert>
    );
  }
  const rows = [
    ...staff.items.map((s) => [
      s.name,
      s.role,
      "Not set",
      <Money key="p" value={inr(s.pay_amount)} />,
      <StatusChip key="s" tone={s.status === "active" ? "success" : "neutral"}>{statusWords(s.status)}</StatusChip>,
    ]),
    ...vendors.items.map((v) => [v.name, "Vendor", v.services.length ? v.services.join(", ") : "Not set", "On job", <StatusChip key="s" tone="success">Active</StatusChip>]),
  ];
  return (
    <div className="space-y-4">
      <PageHeader title="Staff and vendors" description="Staff pay and vendors. Truestead records pay; it does not send it." />
      <ProtoTable
        caption="Staff and vendors"
        columns={[{ h: "Name" }, { h: "Role" }, { h: "Serves" }, { h: "Pay or charge", num: true }, { h: "State" }]}
        rows={rows}
        empty="Nobody added yet."
      />
      <AddStaffOrVendor />
    </div>
  );
}
