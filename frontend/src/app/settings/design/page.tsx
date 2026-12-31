import type { Metadata } from "next";

import { NewDesignSwitch } from "@/components/shell/NewDesignSwitch";

export const metadata: Metadata = { title: "New design" };

export default function Page() {
  return (
    <div className="max-w-prose space-y-4">
      <h1 className="font-serif text-2xl font-semibold">New design</h1>
      <NewDesignSwitch />
    </div>
  );
}
