"""Gmail and Microsoft Graph over HTTPS with a read-only refresh token (research R10)."""

from __future__ import annotations

import base64
import datetime as dt
from typing import Any

import httpx

from pfm.ingestion.infrastructure.mail.port import (
    MailError,
    MailItem,
    MailQuery,
    MessageRef,
    parse_message,
)

GMAIL_TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105
GRAPH_TOKEN_URL = "https://login.microsoftonline.com/common/oauth2/v2.0/token"  # noqa: S105
GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"
GRAPH_API = "https://graph.microsoft.com/v1.0/me"
GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GRAPH_SCOPE = "Mail.Read offline_access"


class _Rest:
    token_url = ""

    def __init__(
        self,
        refresh_token: str,
        client_id: str,
        client_secret: str,
        http: httpx.Client | None = None,
    ) -> None:
        self._refresh = refresh_token
        self._client_id, self._client_secret = client_id, client_secret
        self._http = http or httpx.Client(timeout=30)
        self._access: str | None = None

    def _token(self) -> str:
        if self._access:
            return self._access
        response = self._http.post(
            self.token_url,
            data={
                "grant_type": "refresh_token",
                "refresh_token": self._refresh,
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            },
        )
        if response.status_code in (400, 401):
            raise MailError("The mailbox connection has expired: connect it again.", reconnect=True)
        if response.status_code >= 400:
            raise MailError("The mail provider failed.")
        self._access = str(response.json()["access_token"])
        return self._access

    def _get(self, url: str, **params: Any) -> httpx.Response:
        response = self._http.get(
            url, params=params, headers={"Authorization": f"Bearer {self._token()}"}
        )
        if response.status_code in (401, 403):
            raise MailError("The mailbox connection was refused: connect it again.", reconnect=True)
        if response.status_code >= 400:
            raise MailError("The mail provider failed.")
        return response


class GmailClient(_Rest):
    token_url = GMAIL_TOKEN_URL

    def list_messages(self, query: MailQuery) -> list[MessageRef]:
        senders = " OR ".join(query.senders)
        q = f"from:({senders}) after:{query.since:%Y/%m/%d}"
        if query.folders:
            q += " (" + " OR ".join(f"label:{f}" for f in query.folders) + ")"
        body = self._get(f"{GMAIL_API}/messages", q=q, maxResults=100).json()
        return [
            MessageRef(m["id"], "", dt.datetime.fromtimestamp(0, dt.UTC))
            for m in body.get("messages", [])
        ]

    def fetch(self, ref: MessageRef) -> MailItem:
        body = self._get(f"{GMAIL_API}/messages/{ref.message_id}", format="raw").json()
        raw = base64.urlsafe_b64decode(body["raw"] + "=" * (-len(body["raw"]) % 4))
        return parse_message(raw, ref.message_id)


class GraphClient(_Rest):
    token_url = GRAPH_TOKEN_URL

    def list_messages(self, query: MailQuery) -> list[MessageRef]:
        senders = " or ".join(f"from/emailAddress/address eq '{s}'" for s in query.senders)
        flt = f"({senders}) and receivedDateTime ge {query.since:%Y-%m-%d}T00:00:00Z"
        body = self._get(
            f"{GRAPH_API}/messages", **{"$filter": flt, "$select": "id", "$top": 100}
        ).json()
        return [
            MessageRef(m["id"], "", dt.datetime.fromtimestamp(0, dt.UTC))
            for m in body.get("value", [])
        ]

    def fetch(self, ref: MessageRef) -> MailItem:
        response = self._get(f"{GRAPH_API}/messages/{ref.message_id}/$value")
        return parse_message(response.content, ref.message_id)
