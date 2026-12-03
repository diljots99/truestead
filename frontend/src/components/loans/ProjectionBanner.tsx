import { Alert } from "@/components/ui/Alert";

/** Says that the rows below are projections and lists what they assume (FR-004, FR-016). */
export function ProjectionBanner({ assumptions }: { assumptions: string[] }) {
  return (
    <Alert tone="info" title="Projection, not a fact">
      <ul className="list-disc pl-5">
        {assumptions.map((a) => (
          <li key={a}>{a}</li>
        ))}
      </ul>
    </Alert>
  );
}
