"""EML: subject, sender, date and the text parts (HTML tags stripped). Attachments are not read."""

from __future__ import annotations

import re
from collections.abc import Iterator
from email import message_from_bytes, policy
from email.message import EmailMessage

from pfm.documents.infrastructure.extractors.pages import Page

_TAGS = re.compile(r"<[^>]+>")


def pages(data: bytes) -> Iterator[Page]:
    message = message_from_bytes(data, policy=policy.default)
    assert isinstance(message, EmailMessage)
    lines = [str(message[h]) for h in ("Subject", "From", "To", "Date") if message[h]]
    for part in message.walk():
        if part.get_content_maintype() != "text" or part.get_filename():
            continue
        body = part.get_content()
        lines.append(_TAGS.sub(" ", body) if part.get_content_subtype() == "html" else body)
    yield Page(1, "\n".join(lines).strip())
