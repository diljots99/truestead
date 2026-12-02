# Data Model: Financial Reports (F11)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions are those of F01's data model: UUID v7 `id`; `tenant_id UUID NOT NULL` with row-level
security on every table; no floating-point columns; `created_at`/`created_by`; tables marked
**append-only** reject `UPDATE` and `DELETE` by trigger. Reporting stores **no balances and no
ledger facts**: it stores only frozen report output (a labelled copy with a hash), access metadata and
the files in the vault. Every change listed under "Audit" writes an audit record in the same transaction.

---

## Reporting module (`pfm.reporting`)

### ReportParams (value object, stored inside GeneratedReport)

| Field | Type | Rules |
|---|---|---|
| type | enum `income_expense`, `balance_sheet`, `cash_flow`, `trial_balance`, `schedule`, `annual_pack` | `schedule` also names a `schedule_kind` |
| schedule_kind | enum null `accounts`, `loans`, `cards`, `investments`, `receivables_payables`, `category_detail` | only when type is `schedule` |
| period | object | `{kind: month\|quarter\|fy_quarter\|fy\|calendar_year\|custom, start, end}`. Balance sheet and trial balance use only `end` (as at). `fy` runs 1 Apr–31 Mar; `fy_quarter` Q1 is Apr–Jun |
| comparison | enum `none`, `previous_period`, `same_period_last_year`, `monthly` | `monthly` only for periods of 2–13 months |
| basis | enum `market`, `cost` | default `market`; applies to investments and gold |
| view | enum `responsibility`, `legal` | default `responsibility` |
| scope | object | `{kind: household\|member, person_id}`; a member may only request their own scope |
| include_zero_balances | bool | trial balance only; default false |

All dates are validated: `end >= start`, no future end for final statements (a to-date period is allowed and
stamped as such, US5-4).

### GeneratedReport

A computed report. Rows exist only when the owner saves a report, or when a pack is exported (the export
needs a frozen result). Unsaved on-screen reports are computed on demand and not stored.

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| name | text null | owner's label for saved reports |
| params | jsonb | the `ReportParams` above; immutable |
| generated_at | timestamptz | |
| generated_by | UUID → user | |
| data_state | enum `final`, `provisional` | final only if locking is on and every month touched is locked (research R7, decision Q1) |
| to_date | bool | period includes days not yet ended |
| incomplete | bool | notes list unknown values or stale prices |
| valuation_dates | jsonb | per instrument class, the dates and price publication times used |
| checks | jsonb | list of `{name, expected, actual, difference, ok}`; see "Reconciliation checks" |
| result | jsonb | the statement(s) in the result schema below; money as decimal strings |
| result_hash | char(64) | SHA-256 of the canonical JSON of `result` and `checks` |
| source_index | bytea | compressed list of entry ids (and valuation ids) behind each line key, for explaining differences (research R7.4) |
| saved | bool | false for export-only freezes |
| superseded_by | UUID null → GeneratedReport | set when the owner re-saves a regenerated version |

**Rules**: the row is immutable apart from `saved`, `name` and `superseded_by` (a `GeneratedReportEvent`
history records those changes). Deleting a saved report is a soft removal (owner action, audited); exports
that reference it keep their own copy.

**Audit**: save, rename, remove, regenerate (with outcome: identical, differences, integrity alert).

### Result schema (inside `result`)

```
Statement:
  kind, title, period/as_of, columns: [{key, label, start, end}]          # one column unless comparison
  sections: [Section]
  totals: {key: [Money per column]}
  notes: [{code, severity: info|warning|error, text, line_keys[]}]       # unknown values, uncategorised,
                                                                        # to-date, account started mid-period
Section: {key, label, lines: [Line], subtotal: [Money per column]}
Line:    {key, label, level, values: [Money per column], change: {amount, percent} | null,
          status: Verified|Derived|Inferred|Unknown, held_by_other: bool,
          drill: DrillDescriptor}
DrillDescriptor: {kind: entries|valuations|accounts, account_ids[], category_ids[], tag_cutoff,
                  start, end, as_of, view, scope}
```

`Unknown` values are `null` money with status `Unknown`, never `0.00`. The `drill` descriptor is enough
for the API to list the entries or valuations behind any figure (FR-010) using F01 queries.

### Reconciliation checks

| Check | Statement | Expected | Actual | Failing means |
|---|---|---|---|---|
| `net_worth_equation` | balance sheet | assets − liabilities | reported net worth | classification or rounding error |
| `net_worth_movement` | balance sheet | opening + net savings + Δ market value + other movements | closing net worth | missing postings or share changes |
| `cash_flow_ties` | cash flow | Σ sections + opening-balance line | closing − opening cash balances | missing entries or wrong classification |
| `trial_balance_nets` | trial balance | Σ debits | Σ credits | ledger invariant broken (should be impossible) |
| `schedule_ties` | each schedule | schedule total | corresponding statement line | schedule or statement builder error |
| `monthly_sums` | monthly layout | Σ monthly columns | period total | builder error |
| `locked_regeneration` | regenerate | saved `result_hash` | recomputed hash | integrity alert (locked period only) |

A failed check is shown on the report and in the API (`checks[].ok = false`); it never blocks generation,
and an export of a report with a failed check carries the failure in its `Check` sheet and PDF notes.

### ReportExport

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| report_id | UUID → GeneratedReport | the frozen result exported |
| format | enum `xlsx`, `pdf` | an annual pack is one file per format |
| status | enum `queued`, `running`, `succeeded`, `failed` | transitions only forward |
| document_id | UUID null → vault document | set when stored; null while not succeeded |
| content_hash | char(64) null | of the file bytes |
| failure_reason | text null | plain language; no partial file exists on failure |
| requested_by / requested_at | | |
| reauthenticated_at | timestamptz | must be within `REPORTS_REAUTH_WINDOW_SECONDS` (default 300) before `requested_at` |
| idempotency_key | text | unique per tenant |

**Audit**: request, success, failure, download.

### GuestGrant

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| guest_user_id | UUID → user | a user with role `guest` (identity extension, research R10) |
| invited_email | text | field-level encrypted |
| status | enum `invited`, `active`, `revoked` stored; `expired` is derived on read from `expires_at` | no daily job; every request checks `expires_at` |
| expires_at | timestamptz | required; no grant without an end |
| periods | jsonb | list of `{start, end}` the guest may see; a linked export's period must fall inside one of them |
| pack_kinds | jsonb | list of allowed report types (`annual_pack`, `income_expense`, …; `tax_summary` is added when F14 exists); a linked export's type must be listed |
| granted_by / revoked_by / revoked_at | | |

**GuestGrantExport** links a grant to the specific `ReportExport` rows it exposes (the owner picks the
packs; periods and kinds are validated against the export's params). A guest sees only linked exports.

**Audit**: invite, accept, grant change, revoke, expiry.

### GuestAccessEvent (append-only)

`grant_id`, `at`, `action` (`sign_in`, `sign_in_failed`, `list`, `view`, `download`, `refused`), `export_id`
null, `ip_hash`, `user_agent`, `outcome`. Visible to the owner.

### ShareLink

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| export_id | UUID → ReportExport | status must be `succeeded`; points to the stored vault copy |
| token_hash | char(64) | SHA-256 of the 256-bit token; unique across tenants; the token itself is never stored |
| password_hash | text | Argon2id; the password is never stored or shown |
| expires_at | timestamptz | default now + 7 days, maximum now + 30 days, checked on create |
| max_downloads | int null | ≥ 1 when set |
| download_count | int | updated only by the atomic guarded statement |
| failed_attempts | int | reset on success |
| locked_until | timestamptz null | after 10 failures |
| revoked_at / revoked_by | | |

State is derived: `active` (not revoked, not expired, downloads left), `expired`, `exhausted`, `revoked`,
`removed` (vault file deleted, decision Q9).

**Audit**: create, revoke.

### ShareLinkAccessEvent (append-only)

`link_id`, `at`, `outcome` (`unlocked`, `wrong_password`, `locked`, `downloaded`, `expired`, `revoked`,
`exhausted`, `unknown_token`), `ip_hash`, `user_agent`. Unknown-token events are **not** stored here: they go to `PublicAccessLog`.

### PublicAccessLog (non-tenant, append-only)

`at`, `endpoint`, `token_prefix_hash` (first 6 hex characters of the token hash), `ip_hash`, `user_agent`, `outcome`
(`unknown_token`, `invalid_ticket`, `rate_limited`). No `tenant_id` and no owner access, to avoid a tenant-scoping
leak; readable only by the platform operator and kept for the audit-log retention period. Used for rate limiting
and abuse review.

### DownloadTicket

Short-lived (5 min), single-use ticket created at unlock: `link_id`, `ticket_hash`, `expires_at`, `used_at`.

---

## Worked test households (test fixtures, not tables)

`tests/fixtures/anonymised/f11/<household>/` with `seed/` (accounts, people, categories, entries,
valuations as YAML/CSV loaded through public application services), `expected/` (one CSV per
statement and schedule, every figure hand-computed) and `HOWTO.md` (how the expected figures were
derived, independent of the code). See research R14.

## Relationships

- `GeneratedReport` 1—n `ReportExport` 1—n `ShareLink`; `ReportExport` n—n `GuestGrant` via
  `GuestGrantExport`.
- `ReportExport.document_id` → vault `Document` (F03, through `documents.application`).
- Reporting reads, but never owns: `LedgerAccount`, `JournalLine`, `CategoryTag`, `Period` (F01), account
  classification and shares (F02), valuations and realised gains (F06), loan and card schedules (F05, F06
  cards).

## Retention

Saved reports and exports are kept until the owner removes them (decision Q9: no automatic expiry). Access events are kept
as long as the audit log. Share-link and ticket rows are kept for audit after expiry; their tokens were never
stored.

## Indexes and constraints (summary)

- `generated_report(tenant_id, saved, generated_at DESC)`; `(tenant_id, result_hash)`.
- `report_export(tenant_id, report_id)`; unique `(tenant_id, idempotency_key)`.
- `share_link(token_hash)` unique; `(tenant_id, export_id)`.
- `guest_grant(tenant_id, guest_user_id)`; check `expires_at > created_at`.
- A guest can never be linked to a `GuestGrantExport` of another tenant (composite foreign keys include
  `tenant_id`).
- All guarded counters use a single `UPDATE ... WHERE` statement; there is no read-then-write.
