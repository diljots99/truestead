import Link from "next/link";

import { HORIZONS } from "@/lib/obligations";

/** How far ahead to look, as plain links so it works without script. */
export function HorizonLinks({
  current,
  base = "/upcoming",
  options = HORIZONS,
}: {
  current: number;
  base?: string;
  options?: readonly number[];
}) {
  return (
    <nav aria-label="How far ahead" className="flex gap-4 text-sm">
      {options.map((days) =>
        days === current ? (
          <span key={days} aria-current="page" className="font-medium">
            Next {days} days
          </span>
        ) : (
          <Link key={days} href={`${base}?horizon_days=${days}`} className="underline">
            Next {days} days
          </Link>
        ),
      )}
      {base === "/upcoming" ? (
        <Link href="/upcoming/calendar" className="underline">
          Calendar
        </Link>
      ) : null}
    </nav>
  );
}
