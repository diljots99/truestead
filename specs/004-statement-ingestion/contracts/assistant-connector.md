# Assistant connector contract (F03, FR-009c)

**Feature**: [../spec.md](../spec.md) | **Plan**: [../plan.md](../plan.md) | **REST**: [openapi.yaml](openapi.yaml)
(`/assistant/*`) | **Reader language**: [reader-spec.schema.json](reader-spec.schema.json)

The connector lets the owner's own AI assistant (for example Claude) study a statement in an unknown
format and create or fix a deterministic **reader** for it. The assistant is used only to create or fix
a reader. Routine imports never call it (SC-001a).

## Shape

- A **Model Context Protocol (MCP) server** over Streamable HTTP, run as the `assistant-mcp` adapter
  service. It has no business logic: every tool below is a call to the REST endpoint named beside it, with
  the caller's OAuth access token. Authorisation, scope checks, redaction and audit all happen in the API.
- The server's MCP endpoint is `https://<host>/mcp`. Tools are listed in the MCP `tools/list` response
  with the JSON schemas below.

## Authorisation (owner-controlled)

1. The owner opens **Settings → Assistant** and chooses "Connect an assistant". The page shows the MCP
   address to paste into the assistant's connector settings.
2. The assistant starts an OAuth 2.1 authorization-code flow with PKCE (discovery metadata and dynamic
   client registration are served by the platform). The owner sees a consent page that states, in plain
   language, what the assistant will be able to do and see (the scope list, the redaction level, and the
   expiry), and approves or declines. Only the owner can grant.
3. Tokens are short-lived with refresh, stored hashed, and listed on the Assistant settings page with
   their last use. The owner can **revoke at once**; revocation stops all access immediately and saved
   readers keep working (US8 scenario 6).
4. **Fallback** if an assistant cannot do the OAuth flow: the owner generates a revocable bearer token with
   the same scopes. It is shown once, stored hashed, and appears as a grant.

## Scopes (least privilege)

| Scope | Allows |
|---|---|
| `readers:read` | list the household's readers, read a reader's current definition, versions and sample summaries, read the reader schema |
| `statements:read_for_review` | list statements in review that need a reader; read the redacted layout text of those only |
| `readers:validate` | dry-run a definition against sample statements |
| `readers:submit` | submit a new reader or a fix; saved only if every sample passes the gate exactly |
| `imports:rerun` | re-run a statement that is in review |

**Nothing else is reachable.** There is no scope for ledger entries, balances, accounts, categories,
posted statements (other than those already attached to a reader as samples), the vault at large,
mailboxes, mail content, other households, or any write beyond saving a reader and re-running an import
in review. A call outside the grant or outside a scope is refused and audited.

## What the assistant receives

- **Layout text**, not the file: pages with lines and words and their positions (so it can write column
  rules), or sheets with rows. Amounts, dates and narrations are kept, because a reader needs them.
- **Redaction** is applied on the server before anything leaves, at the level the owner granted:
  - `standard`: account and card numbers masked to the last four digits; PAN, Aadhaar, phone numbers and
    email addresses replaced with fixed placeholders;
  - `strict`: also holder names and addresses in the header region.
  Redaction keeps the same character positions where possible so patterns written against the redacted
  text still match the real text. The reader engine runs on the real text; the placeholders are
  recognised by the platform and never appear in saved definitions' sample data.
- Only statements in `needs_review` with reason `format_unrecognised` or `reader_needs_fix`, or already
  attached to a reader as a sample, are visible.

## Tools

All tool results are JSON. Errors use the API's problem details.

### `get_reader_schema`
- **REST**: `GET /reader-schema` (scope `readers:read`).
- **Input**: none. **Output**: the JSON Schema of a reader definition and a short list of worked
  examples (built-in readers' public definitions), so the assistant knows the language.

### `list_review_statements`
- **REST**: `GET /assistant/review-statements` (scope `statements:read_for_review`).
- **Output**: `[{import_id, institution_hint, statement_type, review_reason, page_count}]`.

### `get_statement_layout`
- **REST**: `GET /assistant/review-statements/{importId}/text` (scope `statements:read_for_review`).
- **Input**: `import_id`. **Output**: the redacted layout (see `AssistantLayout` in the OpenAPI file).

### `list_readers` and `get_reader`
- **REST**: `GET /assistant/readers`, `GET /assistant/readers/{readerId}` (scope `readers:read`).
- **Output**: readers with status, current version, definition, versions and sample summaries (period,
  role, line count). Sample **text** is fetched with `get_statement_layout` only when the sample's import
  is itself in review; otherwise the assistant works from summaries and from the statements the owner
  attached.

### `validate_reader`
- **REST**: `POST /assistant/readers/validate` (scope `readers:validate`).
- **Input**: `{reader_id?, definition, sample_import_ids[1..24], note?}`.
- **Behaviour**: validates the definition against the schema, then reads every sample **twice** with the
  real engine and runs the gate. **Saves nothing.**
- **Output**: `{saved: false, schema_errors[], results[{import_id, passed, deterministic, gate, line_count,
  first_failure}]}`.

### `submit_reader`
- **REST**: `POST /assistant/readers/submit` (scope `readers:submit`).
- **Input**: the same as `validate_reader`. For a fix, `reader_id` is the reader being fixed.
- **Behaviour**: runs `validate_reader` and **saves a new version only if every submitted sample, and
  every sample already attached to the reader, passes the gate exactly and reads identically twice**
  (FR-009d). Otherwise nothing is saved and the per-sample failures are returned (HTTP 422).
- **Output**: on success the reader (new version number, samples linked, status `active`); the samples
  stay in the vault, linked to the reader.
- **Idempotent** by the `Idempotency-Key` header the adapter sets from the tool call id.

### `rerun_import`
- **REST**: `POST /assistant/imports/{importId}/rerun` (scope `imports:rerun`).
- **Behaviour**: re-reads a statement that is in review with the current reader. It does not post
  anything: posting follows the normal rules (auto-post only when verified and decision-free, and never
  for a statement that was in review for a reader fix unless the owner's setting allows it).
- **Output**: the import summary with its new state and gate result.

## Guarantees

- **Deterministic by construction**: a saved reader is data run by the platform's engine; no tool returns
  or executes code (FR-009a).
- **Audited**: every call writes an audit record with channel `assistant`, the grant, the tool and the
  import id, and appears under the grant's activity (FR-009c, FR-034).
- **Revocable**: revoking a grant invalidates its tokens immediately (SC-001a, US8 scenario 6).
- **Injection-resistant**: statement text is untrusted input to the assistant. The connector cannot read
  the ledger or change records, and a malicious or mistaken reader can do nothing except fail the gate.
- **Rate-limited**: per grant, to stop a runaway assistant (default 60 calls per minute).
