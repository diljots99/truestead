import type { LucideIcon } from "lucide-react";

export type PlaceId =
  | "home"
  | "review"
  | "transactions"
  | "accounts"
  | "bills"
  | "payments"
  | "property"
  | "plan"
  | "wealth"
  | "records"
  | "people"
  | "settings"
  | "record";

export type ScreenStatus = "moved" | "laid-out" | "waiting-backend" | "coming-soon";

export interface Tab {
  id: string;
  label: string;
  href: string;
}

export interface Place {
  id: PlaceId;
  label: string;
  href: string;
  icon: LucideIcon;
  tabs: readonly Tab[];
  /** The one plain sentence shown under the place name (the prototype's place header). */
  intro?: string;
  /** Shown as "Coming soon" until its own feature ships (FR-013, FR-017). */
  comingSoon?: boolean;
}

export interface ScreenEntry {
  /** App Router path with route groups removed, e.g. `/accounts/[id]`. */
  pattern: string;
  place: PlaceId;
  status: ScreenStatus;
}
