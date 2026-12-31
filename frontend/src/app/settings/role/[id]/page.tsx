import type { Metadata } from "next";

import { RolePage } from "@/components/settings/AccessScreens";
import { serverApi } from "@/lib/bff";

export const metadata: Metadata = { title: "Role" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const api = await serverApi();
  const { data } = await api.GET("/people");
  return <RolePage id={id} people={data?.results ?? []} />;
}
