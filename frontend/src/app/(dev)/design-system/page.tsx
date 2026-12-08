import { notFound } from "next/navigation";

import { Gallery } from "@/components/gallery/Gallery";

export const metadata = { title: "Design system gallery" };

/** Dev-only: every component in every state. Production builds answer 404. */
export default function DesignSystemPage() {
  if (process.env.NODE_ENV === "production") notFound();
  return <Gallery />;
}
