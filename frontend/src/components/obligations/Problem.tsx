import { Alert } from "@/components/ui/Alert";

/** The plain-language refusal for a form, or nothing. */
export function FormProblem({ text }: { text: string | null }) {
  return text ? (
    <Alert tone="danger" title="Not saved" live>
      {text}
    </Alert>
  ) : null;
}
