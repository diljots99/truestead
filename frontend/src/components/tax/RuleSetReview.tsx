"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from "@/components/ui/field";
import { dateWords } from "@/lib/networth";
import { approvalWords, type Draft, type RuleSetVersion } from "@/lib/tax";
import { useSend } from "@/lib/useSend";

function DraftCard({ draft, owner }: { draft: Draft; owner: boolean }) {
  const { send, problem } = useSend();
  const [summary, setSummary] = useState("");
  const passed = draft.status === "checked_passed";
  return (
    <li className="space-y-2 rounded-card border border-line-subtle p-4 text-sm">
      <p className="font-medium">
        Draft for assessment year {draft.assessment_year}:{" "}
        {passed ? "checks passed" : draft.status.replaceAll("_", " ")}
      </p>
      {draft.schema_errors.length > 0 ? (
        <ul className="list-disc pl-5">
          {draft.schema_errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      ) : null}
      {draft.rules_without_source.length > 0 ? (
        <p>Rules with no source: {draft.rules_without_source.join(", ")}.</p>
      ) : null}
      <ul>
        {draft.examples.map((x) => (
          <li key={x.name}>
            {x.name}: {x.passed ? "matches the worked example" : "does not match the worked example"}
          </li>
        ))}
      </ul>
      {passed && owner ? (
        <div className="flex flex-wrap items-end gap-2">
          <label className="block">
            <span className="text-fg-secondary">What changed?</span>
            <input
              className="min-h-10 rounded-control border border-line-input bg-surface px-3"
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
            />
          </label>
          <button
            type="button"
            className={BUTTON_PRIMARY}
            onClick={() =>
              send("POST", `/tax/rule-set-drafts/${draft.id}/approve`, { change_summary: summary })
            }
          >
            Approve these rules
          </button>
        </div>
      ) : null}
      {problem ? (
        <p role="alert" className="text-danger-fg">
          {problem}
        </p>
      ) : null}
    </li>
  );
}

function VersionRow({ v, owner }: { v: RuleSetVersion; owner: boolean }) {
  const { send, problem } = useSend();
  return (
    <li className="space-y-1 border-b border-line-subtle py-3 text-sm">
      <p>
        <span className="font-medium">
          Assessment year {v.assessment_year}, version {v.version}
        </span>{" "}
        · {approvalWords(v.approval_state)} · published {dateWords(v.published_at.slice(0, 10))}
      </p>
      <p className="text-fg-secondary">{v.change_summary}</p>
      {v.ca_verifications.map((c) => (
        <p key={c.id}>
          Verified by {c.verifier_name} on {dateWords(c.verified_on)}.
        </p>
      ))}
      {owner && v.approval_state !== "revoked" ? (
        <button
          type="button"
          className={BUTTON_SECONDARY}
          onClick={() => send("POST", `/tax/rule-sets/${v.id}/revoke-approval`, {})}
        >
          Withdraw approval
        </button>
      ) : null}
      {problem ? (
        <p role="alert" className="text-danger-fg">
          {problem}
        </p>
      ) : null}
    </li>
  );
}

/** Rule sets and drafts. Only the owner can approve or withdraw; the figures are never shown without approval. */
export function RuleSetReview({
  versions,
  drafts,
  owner,
}: {
  versions: RuleSetVersion[];
  drafts: Draft[];
  owner: boolean;
}) {
  return (
    <div className="space-y-6">
      <Alert tone="info" title="Rules are approved by you, not by this app">
        An assistant can draft a year&apos;s rules from the official sources. Check the changes and the worked
        examples, then approve. Ask your chartered accountant to verify them if you want a second pair of
        eyes.
      </Alert>
      {drafts.length > 0 ? (
        <section className="space-y-2">
          <h2 className="font-medium">Drafts waiting for review</h2>
          <ul className="space-y-3">
            {drafts.map((d) => (
              <DraftCard key={d.id} draft={d} owner={owner} />
            ))}
          </ul>
        </section>
      ) : null}
      <section>
        <h2 className="font-medium">Approved and published rules</h2>
        {versions.length === 0 ? <p className="text-sm">No rules have been published yet.</p> : null}
        <ul>
          {versions.map((v) => (
            <VersionRow key={v.id} v={v} owner={owner} />
          ))}
        </ul>
      </section>
    </div>
  );
}
