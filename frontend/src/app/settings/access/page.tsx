import type { Metadata } from "next";

import { AccessPage } from "@/components/settings/AccessScreens";
import { serverApi } from "@/lib/bff";

export const metadata: Metadata = { title: "Users and access" };

export default async function Page() {
  const api = await serverApi();
  const { data } = await api.GET("/people");
  return <AccessPage people={data ? (data.results ?? []) : null} />;
}
