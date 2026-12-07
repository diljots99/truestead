# Using Truestead from your own AI client (MCP)

Truestead ships a small MCP connector, `pfm.ingestion.mcp_platform`, with two tools:

- **`search`**: finds operations in the platform's API by what they do ("add expense", "net worth",
  "loans"), and shows their parameters and body fields.
- **`execute`**: calls one operation (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`) as you.

It has no logic of its own. Every call goes to the platform's REST API with **your access token**, so
the app's rules apply exactly as when you use the screens: your role, household isolation, write-once
ledger entries, validation and the audit trail. Nothing is reachable that you could not do yourself.

## Safety model

- **You make the token, and it is read-only unless you say otherwise.** `--write` adds permission to
  record, edit and delete. Without it, any change is refused (403).
- **Tokens expire** (1 to 90 days), are stored hashed, can be **revoked at once** in Settings →
  Assistant, and stop working if their maker is no longer the household owner.
- **Every call is audited and rate limited** (60 a minute). Changes made through a token are
  recorded on the `assistant` channel with the token's id, so they can be told apart from you using
  the app.
- **The connector tells the AI to ask you before any change.** That is a prompt, not a lock: the lock
  is the read-only default. Give a write token only to a client you trust, for a short time.
- The platform never moves money. Recording a payment records that it happened; it does not make it.
- Constitution VI says the *AI assistant feature* answers read-only and guidance never acts alone.
  This connector is your own credential, used on your instruction, so it is a different thing; the
  owner should confirm that reading before relying on write tokens.

## Set up

1. Run the app against your database (see [local-development.md](local-development.md)).
2. Make a token (from `backend/`). Read-only first:

   ```powershell
   uv run python manage.py create_mcp_token --email you@example.com --name "My AI client" --days 30
   ```

   Add `--write` when you want it to be able to change things. The token is written to
   `.env.local-token` at the repository root (git-ignored); it is never printed.
3. Add the connector to your AI client. It starts as a local command and talks over stdio.

   **Claude Code:**

   ```powershell
   claude mcp add truestead -e TRUESTEAD_API_URL=http://localhost:8000/api/v1 -e TRUESTEAD_TOKEN=<token from .env.local-token> -- uv run --directory <path to repo>\backend python -m pfm.ingestion.mcp_platform
   ```

   **Claude Desktop** (`claude_desktop_config.json`):

   ```json
   {
     "mcpServers": {
       "truestead": {
         "command": "uv",
         "args": ["run", "--directory", "<path to repo>\backend", "python", "-m", "pfm.ingestion.mcp_platform"],
         "env": { "TRUESTEAD_API_URL": "http://localhost:8000/api/v1", "TRUESTEAD_TOKEN": "<token>" }
       }
     }
   }
   ```

4. Ask: "search Truestead for how to list my accounts", then "show my accounts".

To serve it over the network instead of stdio, set `MCP_TRANSPORT=streamable-http`.

## Tips

- `search` first when you do not know a path; `execute` takes the path without `/api/v1`.
- Writes need an `Idempotency-Key`; the connector adds one to every non-`GET` call.
- Big answers are cut at 60,000 characters; add filters or a smaller `limit` in `query`.
- A new token each time you rotate: revoke the old one in Settings → Assistant.
