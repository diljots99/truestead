"use client";

import { useState } from "react";

import {
  type PersonOption,
  type ShareRow,
  ShareEditor,
  sharesComplete,
  toApiShares,
} from "@/components/accounts/ShareEditor";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { type InstrumentHit, searchInstruments } from "@/lib/investmentsClient";

import { useAction } from "./useAction";

export const LISTED_KINDS: [string, string][] = [
  ["mutual_fund", "Mutual fund"],
  ["stock", "Stock"],
  ["etf", "ETF"],
  ["reit_invit", "REIT or InvIT"],
  ["bond", "Bond"],
  ["sgb", "Sovereign gold bond"],
  ["nps", "NPS scheme"],
];
export const MANUAL_KINDS: [string, string][] = [
  ["unlisted_share", "Unlisted shares"],
  ["p2p", "Peer-to-peer lending"],
  ["post_office", "Post Office scheme"],
  ["other_manual", "Something else"],
  ["ppf", "PPF"],
  ["epf", "EPF"],
];
const NO_CUSTOM = new Set(["ppf", "epf"]);

/** Add a holding. Listed kinds pick an instrument from the shared list; the rest are described by
 * name. A full identifier is sent once and only its last four characters are shown afterwards. */
export function HoldingForm({
  people,
  ownerPersonId,
  today,
}: {
  people: PersonOption[];
  ownerPersonId: string;
  today: string;
}) {
  const { run, problem, setProblem, busy } = useAction();
  const [kind, setKind] = useState("mutual_fund");
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<InstrumentHit[]>([]);
  const [instrument, setInstrument] = useState<InstrumentHit | null>(null);
  const [rows, setRows] = useState<ShareRow[]>([
    { personId: ownerPersonId, legal: "100", responsibility: "100", linked: true },
  ]);
  const listed = LISTED_KINDS.some(([k]) => k === kind);

  async function search() {
    setHits(await searchInstruments(query.trim()));
  }

  async function submit(form: HTMLFormElement) {
    const value = (name: string) => (form.elements.namedItem(name) as HTMLInputElement).value.trim();
    if (!value("name") || !value("from")) {
      setProblem("Give the holding a name and the date you started holding it.");
      return;
    }
    if (listed && !instrument) {
      setProblem("Search for the fund, stock or scheme and pick it from the list.");
      return;
    }
    if (!sharesComplete(rows)) {
      setProblem("Who holds it must add up to 100% in both columns.");
      return;
    }
    await run("POST", "/holdings", {
      kind,
      display_name: value("name"),
      effective_from: value("from"),
      shares: toApiShares(rows),
      instrument_id: listed ? instrument?.id : undefined,
      custom_kind: !listed && !NO_CUSTOM.has(kind) ? kind : undefined,
      identifier: value("identifier") || undefined,
      identifier_kind: value("identifier") ? value("identifier_kind") : undefined,
    });
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget);
      }}
      className="max-w-reading space-y-4"
      noValidate
    >
      {problem ? (
        <Alert tone="danger" title="This holding wasn't saved" live>
          {problem}
        </Alert>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="space-y-1 text-sm">
          <span>Kind</span>
          <select
            className={FIELD}
            value={kind}
            onChange={(e) => {
              setKind(e.target.value);
              setInstrument(null);
            }}
          >
            <optgroup label="Priced from published files">
              {LISTED_KINDS.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </optgroup>
            <optgroup label="Valued by you or a statement">
              {MANUAL_KINDS.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </optgroup>
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span>Name</span>
          <input name="name" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Held since</span>
          <input name="from" type="date" max={today} className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Folio, demat or account number (optional)</span>
          <input name="identifier" autoComplete="off" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>What that number is</span>
          <select name="identifier_kind" className={FIELD} defaultValue="folio">
            <option value="folio">Folio</option>
            <option value="demat">Demat account</option>
            <option value="pran">PRAN</option>
            <option value="uan">UAN</option>
            <option value="account">Account</option>
          </select>
        </label>
      </div>
      {listed ? (
        <div className="space-y-2">
          <label className="block space-y-1 text-sm">
            <span>Search the fund, stock or scheme</span>
            <input className={FIELD} value={query} onChange={(e) => setQuery(e.target.value)} />
          </label>
          <button type="button" className={BUTTON_SECONDARY} onClick={() => void search()}>
            Search
          </button>
          <ul className="space-y-1" aria-label="Search results">
            {hits.map((h) => (
              <li key={h.id}>
                <button
                  type="button"
                  className="text-left text-sm underline"
                  aria-pressed={instrument?.id === h.id}
                  onClick={() => setInstrument(h)}
                >
                  {h.name} ({h.identifier})
                </button>
              </li>
            ))}
          </ul>
          {instrument ? <p className="text-sm">Chosen: {instrument.name}</p> : null}
        </div>
      ) : null}
      <fieldset className="space-y-2">
        <legend className="font-semibold">Who holds it</legend>
        <ShareEditor people={people} rows={rows} onChange={setRows} />
      </fieldset>
      <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
        {busy ? "Saving the holding" : "Save the holding"}
      </button>
    </form>
  );
}
