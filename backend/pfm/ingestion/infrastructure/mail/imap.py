"""IMAP over TLS with an app password (never the main password, FR-030). Read-only: the mailbox is
opened with `readonly=True`, so nothing is marked read, moved or deleted."""

from __future__ import annotations

import imaplib
import ssl
from collections.abc import Callable
from typing import Any

from pfm.ingestion.infrastructure.mail.port import (
    MailError,
    MailItem,
    MailQuery,
    MessageRef,
    parse_message,
)

Connect = Callable[[str, int], Any]


def _tls(host: str, port: int) -> Any:
    return imaplib.IMAP4_SSL(host, port, ssl_context=ssl.create_default_context())


class ImapClient:
    def __init__(
        self, host: str, port: int, user: str, app_password: str, connect: Connect = _tls
    ) -> None:
        self._host, self._port, self._user, self._password = host, port, user, app_password
        self._connect = connect

    def _open(self, folder: str) -> Any:
        try:
            conn = self._connect(self._host, self._port)
            conn.login(self._user, self._password)
            conn.select(f'"{folder}"', readonly=True)
        except imaplib.IMAP4.error as exc:
            raise MailError(
                "The mailbox did not accept the saved password.", reconnect=True
            ) from exc
        except OSError as exc:
            raise MailError("The mailbox could not be reached.") from exc
        return conn

    def list_messages(self, query: MailQuery) -> list[MessageRef]:
        refs: list[MessageRef] = []
        for folder in query.folders or ("INBOX",):
            conn = self._open(folder)
            try:
                for sender in query.senders:
                    since = query.since.strftime("%d-%b-%Y")
                    status, data = conn.search(None, "FROM", f'"{sender}"', "SINCE", since)
                    if status != "OK":
                        continue
                    for num in (data[0] or b"").split():
                        refs.append(
                            MessageRef(f"{folder}:{num.decode()}", sender.lower(), query_epoch())
                        )
            finally:
                conn.logout()
        return refs

    def fetch(self, ref: MessageRef) -> MailItem:
        folder, _, num = ref.message_id.rpartition(":")
        conn = self._open(folder)
        try:
            status, data = conn.fetch(num, "(BODY.PEEK[])")
            if status != "OK" or not data or not data[0]:
                raise MailError("The message could not be fetched.")
            return parse_message(bytes(data[0][1]), ref.message_id)
        finally:
            conn.logout()


def query_epoch() -> Any:
    import datetime as dt

    return dt.datetime.fromtimestamp(0, dt.UTC)
