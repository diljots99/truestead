"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { ProtoCard } from "@/components/ui/Page";
import { Select } from "@/components/ui/Select";
import { f05 } from "@/lib/f05";

const ROLES = ["Caretaker", "Cleaner", "Gardener", "Vendor"].map((r) => ({ value: r, label: r }));

/** "Add staff or a vendor": staff go to /staff, a vendor to /vendors. Truestead records pay; it does not send it. */
export function AddStaffOrVendor() {
  const router = useRouter();
  const [role, setRole] = useState("Caretaker");
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const name = String(form.get("name") ?? "").trim();
    const pay = String(form.get("pay") ?? "").trim();
    setBusy(true);
    const result =
      role === "Vendor"
        ? await f05("POST", "/vendors", { name, services: pay ? [pay] : [] }, "Couldn't add that. Nothing was changed.")
        : await f05("POST", "/staff", { name, role, pay_amount: pay || "0" }, "Couldn't add that. Nothing was changed.");
    setBusy(false);
    setMessage(result.ok ? { ok: true, text: "Added." } : { ok: false, text: result.message });
    if (result.ok) {
      (event.target as HTMLFormElement).reset();
      router.refresh();
    }
  }

  return (
    <ProtoCard title="Add staff or a vendor">
      <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => void submit(e)} aria-label="Add staff or a vendor">
        <Input label="Name" name="name" required />
        <Select label="Role" name="role" options={ROLES} value={role} onChange={(e) => setRole(e.target.value)} />
        <Input
          label={role === "Vendor" ? "What they do (optional)" : "Pay or usual charge (₹)"}
          name="pay"
          inputMode={role === "Vendor" ? "text" : "decimal"}
        />
        <Button type="submit" disabled={busy}>Add</Button>
      </form>
      {message ? (
        <Alert tone={message.ok ? "success" : "danger"} title={message.ok ? "Done" : "Not saved"} live>
          {message.text}
        </Alert>
      ) : null}
    </ProtoCard>
  );
}
