# Data Model: AI Financial Assistant (F21)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions follow [F01](../001-ledger-core/data-model.md): UUID v7 ids, `tenant_id NOT NULL` + RLS on every
table, `created_at/created_by`, audit in the same transaction. The assistant stores **no financial facts**:
only questions, answers, references to computations, and settings. "enc" = field-level encrypted (Principle X).

## Module `pfm.assistant`

### AssistantSettings (one per tenant)

| Field | Type | Rules |
|---|---|---|
| mode | enum `off`, `in_platform`, `external` | default `off`; changes need owner role; `external` needs an active ProviderOptIn |
| provider | text null | required when `external`; one provider at a time |
| retention_days | int | default 90; `0` = do not keep after session; max 365 |
| daily_question_limit, daily_external_token_limit | int | defaults per Q6 (100 questions/day, 200k external tokens/day) |
| updated_by/at | | audited |

### ProviderOptIn (append-only)

| Field | Type | Rules |
|---|---|---|
| provider | text | e.g. `anthropic` |
| action | enum `granted`, `withdrawn` | |
| data_categories_shown | text[] | what the owner was shown at opt-in |
| reauthenticated_at | timestamp | required for `granted` |
| actor_id, at | | |

Active opt-in = latest row per provider is `granted`. Withdrawing sets mode to `in_platform` or `off`
(owner's choice at withdrawal) in the same transaction.

### Conversation

| Field | Type | Rules |
|---|---|---|
| id, owner_user_id | UUID | conversations belong to the asker; not visible to other members |
| title | text enc | first question, truncated |
| mode, provider | | fixed at creation (provider pinned, FR-012) |
| (no state column) | | Deleting a conversation physically removes the row after confirmation; only the disclosure metadata remains (see Retention and deletion) |
| expires_at | timestamp null | from retention |
| redaction_map | bytea enc | external mode only; placeholder↔identifier |

### Message

| Field | Type | Rules |
|---|---|---|
| conversation_id, seq | | unique together |
| role | enum `user`, `assistant` | |
| text | text enc | assistant text holds figure tokens, rendered at read time from `figures` |
| status | enum `pending`, `answered`, `not_in_data`, `declined`, `clarify`, `failed` | see transitions |
| interpretation | jsonb | dates, accounts, categories, ownership view, as server-built |
| figures | jsonb | `[{id, value(decimal string)|null, currency, kind, label, warnings[], citation_ids[]}]` as displayed |
| processed_in | enum `in_platform`, `external` + provider | shown with each answer |
| refusal_reason | enum null | `change_request`, `payment`, `recommendation`, `external_fact`, `permission`, `unsupported_language` |
| link | jsonb null | screen to do it yourself (action declines) |

State: `pending → answered | not_in_data | declined | clarify | failed`. Terminal after set; a follow-up is a new message.

### Citation

| Field | Type | Rules |
|---|---|---|
| message_id, figure_id | | |
| capability_key | text | registry key, versioned |
| parameters | jsonb | validated args used |
| target_route | text | UI deep link to rows, holdings or documents |
| row_refs | jsonb | ids of backing entries/holdings/documents (no values) |

Opening a citation re-runs the capability read as the current user; a user without access sees "not available".

### DisclosureLogEntry (append-only; content purgeable)

| Field | Type | Rules |
|---|---|---|
| id, conversation_id, message_seq | | conversation_id kept after deletion |
| provider, sent_at | | |
| content | text enc null | exact redacted outbound payload; nulled when the conversation is deleted |
| content_sha256, byte_size | | kept permanently |
| blocked | bool | a send blocked by the post-redaction scan is logged with no content |

### CapabilityCall (audit-adjacent read log)

| Field | Type | Rules |
|---|---|---|
| message_id, capability_key, parameters_hash, duration_ms, outcome | | one per read; mirrors audit records; no values |

### EvaluationRun / EvaluationCaseResult (tenant-scoped: `tenant_id NOT NULL` and RLS like every table; they hold no user content)

| Field | Type | Rules |
|---|---|---|
| run_id, model_ref, mode, started_at, summary | | summary: SC-001/002/003/004/005 metrics |
| case_id, category, passed, fabricated_figures, notes | | per case |

The reference cases themselves live in files (`tests/fixtures/anonymised/assistant-eval/`), not in tables.

## Audit actions (append to F01 audit)

`assistant.question`, `assistant.capability_read`, `assistant.disclosure`, `assistant.disclosure_blocked`,
`assistant.optin_granted`, `assistant.optin_withdrawn`, `assistant.mode_changed`, `assistant.conversation_deleted`,
`assistant.export`, `assistant.refused`. The audit record for `assistant.question` stores the text hash, not the text.

## Retention and deletion

- Daily purge removes conversations past `expires_at` (messages, citations, redaction map, disclosure content).
- Deleting all history deletes in a single transaction; DisclosureLogEntry rows keep metadata only.
- Tenant export includes conversations and disclosure metadata; tenant deletion removes all of it.
