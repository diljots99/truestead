import type { Metadata } from "next";

import { AccessLogPage } from "@/components/settings/AccessScreens";

export const metadata: Metadata = { title: "Access log" };

export default function Page() {
  return <AccessLogPage />;
}
