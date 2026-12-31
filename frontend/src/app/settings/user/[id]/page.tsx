import type { Metadata } from "next";

import { UserPage } from "@/components/settings/AccessScreens";
import { serverApi } from "@/lib/bff";

export const metadata: Metadata = { title: "Person with access" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const api = await serverApi();
  const { data } = await api.GET("/people");
  return <UserPage id={id} people={data?.results ?? []} />;
}
