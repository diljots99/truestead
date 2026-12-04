import Link from "next/link";

/** Marks anything the forecast says as a projection, with a way to see what it rests on. */
export function ProjectionLabel({ assumptionsUrl = "/forecast/assumptions" }: { assumptionsUrl?: string }) {
  return (
    <p className="flex flex-wrap items-center gap-2 text-sm text-fg-secondary">
      <span className="rounded-control border border-dashed border-line-default px-2 py-0.5 text-xs font-medium">
        Projection
      </span>
      <span>An estimate, not a record.</span>
      <Link className="text-fg-link underline hover:text-fg-link-hover" href={assumptionsUrl}>
        See the assumptions
      </Link>
    </p>
  );
}
