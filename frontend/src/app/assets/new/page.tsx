import type { Metadata } from "next";

import { type Candidate, RegisterForm } from "@/components/assets/RegisterForm";
import { assetsGet } from "@/lib/assetsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { NewAssetScreen } from "@/components/wealth/AssetsScreens";

export const metadata: Metadata = { title: "Add an asset" };

export default async function NewAssetPage() {
  const found = await assetsGet<{ items?: Candidate[]; results?: Candidate[] } | Candidate[]>(
    "/purchase-candidates",
  );
  const candidates = Array.isArray(found) ? found : (found?.items ?? found?.results ?? []);
  if (await newDesignOn()) return <NewAssetScreen form={<RegisterForm candidates={candidates} />} />;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Add an asset</h1>
      <RegisterForm candidates={candidates} />
    </div>
  );
}
