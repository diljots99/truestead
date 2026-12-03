import Link from "next/link";

import { FigureCard } from "@/components/networth/FigureCard";
import { dateWords, type ForecastTile } from "@/lib/networth";

/** The six-month projection, kept apart and labelled "Estimate". It is never part of any total. */
export function ProjectionFrame({ tile }: { tile: ForecastTile | null }) {
  if (tile === null) return null;
  return (
    <section
      aria-label="In six months"
      className="space-y-3 rounded-card border border-dashed border-line-default bg-surface-sunken p-4"
    >
      <h2 className="text-sm font-medium text-fg-secondary">In six months</h2>
      {tile.available ? (
        <>
          <div className="grid gap-3 md:grid-cols-2">
            <FigureCard title="Projected net worth" value={tile.projected_net_worth} label="Estimate" />
            <FigureCard
              title="Projected available money"
              value={tile.projected_available_money}
              label="Estimate"
            />
          </div>
          <p className="text-sm text-fg-secondary">
            Estimate{tile.horizon_date ? ` for ${dateWords(tile.horizon_date)}` : ""}
            {tile.forecast_as_of ? `, made on ${dateWords(tile.forecast_as_of)}` : ""}. It is not part of any
            total above.{" "}
            {tile.assumptions_link ? (
              <Link className="text-fg-link underline hover:text-fg-link-hover" href={tile.assumptions_link}>
                See the assumptions
              </Link>
            ) : null}
          </p>
        </>
      ) : (
        <p className="text-sm text-fg-secondary">
          {tile.reason === "no_forecast_yet"
            ? "No forecast has been made yet, so there is nothing to show here."
            : "Forecasts are not available yet."}
        </p>
      )}
    </section>
  );
}
