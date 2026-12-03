# Reader authoring guide (for your assistant)

A **reader** teaches Truestead one statement format. It is data, never code: a JSON document checked
against [`reader-spec.schema.json`](../specs/004-statement-ingestion/contracts/reader-spec.schema.json)
and run by the platform's own engine. The same file and the same reader always give the same lines.
Your assistant is used only to *write or fix* a reader; reading your statements never calls it.

## What your assistant can do

Connect it from **Settings, Assistant access**. It may study statements Truestead could not read (with
account numbers, PAN and phone numbers hidden), test a reader, and save one. It cannot see accounts,
balances or transactions, post anything, or read your mail. Remove its access at any time.

The connector is an MCP server (`python -m pfm.ingestion.mcp_server`) that only calls the platform's
API. Tools: `get_reader_schema`, `list_review_statements`, `get_statement_layout`, `list_readers`,
`get_reader`, `validate_reader`, `submit_reader`, `rerun_import`.

## The steps

1. `list_review_statements`: pick a statement whose reason is `format_unrecognised` or
   `reader_needs_fix`.
2. `get_statement_layout`: lines of text with each word's position (as fractions of the page), or the
   rows of a sheet. Positions let you write column rules.
3. Write the definition. Start from a built-in example in `get_reader_schema`.
4. `validate_reader`: reads every sample **twice** and runs the balance check. Nothing is saved.
5. `submit_reader`: saved only if **every** sample, and every sample already attached to the reader,
   passes the balance check **exactly**. A fix may not change what an earlier sample reads as.
6. `rerun_import`: reads the waiting statement again. Posting follows the normal rules: nothing here
   posts.

## Writing the definition

- `detect.markers`: weighted patterns. The reader is chosen when the score reaches `min_score`. Use the
  bank's name and a heading that only its statements have.
- `fields`: period, opening and closing balance (cards: previous balance and amount due), account last
  four digits. A field's `pattern` has a group named `value`.
- `table`: `mode` is `columns` (word positions), `line_regex` (one pattern per line, with named groups
  `date`, `narration`, `amount` or `debit` and `credit`, `balance`, `reference`) or `sheet_columns`.
- `conventions`: date formats (a date that fits two formats differently goes to review, never guessed),
  thousands and decimal separators, and how debit and credit are shown.
- `narration`: optional rules that split UPI narrations into payee, VPA, reference and bank.

Patterns use RE2: linear time, no backreferences, no look-around. Use `after` and `before` for context.
`hooks` are for built-in readers only and are refused here. A definition is at most 200 KB and 500
patterns.

## Why a statement is refused

The balance check is exact to the paisa and has no override: a running balance that does not follow
from the line before, or lines that do not add up to the closing balance (cards: previous balance plus
purchases minus payments equals the amount due), mean nothing is posted. The review screen shows the
first line where it breaks.
