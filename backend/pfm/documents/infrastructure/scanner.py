"""Malware scanning: the `Scanner` port and a small ClamAV `INSTREAM` client (research R7).

No document content leaves the platform: `clamd` runs on the internal network. A scanner that
cannot be reached fails closed (nothing is stored); callers see `ScannerUnavailable`.
"""

from __future__ import annotations

import socket
import struct
from dataclasses import dataclass
from typing import Protocol

from django.conf import settings

CHUNK = 64 * 1024


class ScannerUnavailable(Exception):
    pass


@dataclass(frozen=True)
class ScanResult:
    clean: bool
    signature: str | None
    engine: str


class Scanner(Protocol):
    def scan(self, data: bytes) -> ScanResult: ...


class ClamdScanner:
    engine = "clamav"

    def __init__(self, host: str, port: int, timeout: float) -> None:
        self.host, self.port, self.timeout = host, port, timeout

    def scan(self, data: bytes) -> ScanResult:
        if not self.host:
            raise ScannerUnavailable("No scanner is configured.")
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout) as sock:
                sock.settimeout(self.timeout)
                sock.sendall(b"zINSTREAM\0")
                for start in range(0, len(data), CHUNK):
                    chunk = data[start : start + CHUNK]
                    sock.sendall(struct.pack("!I", len(chunk)) + chunk)
                sock.sendall(struct.pack("!I", 0))
                reply = b""
                while not reply.endswith(b"\0") and (part := sock.recv(4096)):
                    reply += part
        except OSError as exc:  # refused, reset, timed out
            raise ScannerUnavailable("The scanner could not be reached.") from exc
        text = reply.rstrip(b"\0\n").decode("utf-8", "replace")
        if text.endswith("OK"):
            return ScanResult(True, None, self.engine)
        if text.endswith("FOUND"):
            signature = text.removeprefix("stream:").removesuffix("FOUND").strip()
            return ScanResult(False, signature, self.engine)
        raise ScannerUnavailable("The scanner gave an unexpected answer.")


EICAR = (r"X5O!P%@AP[4\PZX54(P^)7CC)7}$" + "EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*").encode()


class FakeScanner:
    """Test double: flags the EICAR string, can be told to be down."""

    engine = "fake-clamav"

    def __init__(self, *, down: bool = False) -> None:
        self.down = down
        self.seen: list[bytes] = []

    def scan(self, data: bytes) -> ScanResult:
        if self.down:
            raise ScannerUnavailable("The scanner could not be reached.")
        self.seen.append(data)
        if EICAR in data:
            return ScanResult(False, "Eicar-Test-Signature", self.engine)
        return ScanResult(True, None, self.engine)


class SkippedScanner:
    """Local development only (`SCAN_BYPASS_LOCAL`): passes every file and says so in the record."""

    engine = "skipped-local"

    def scan(self, data: bytes) -> ScanResult:
        return ScanResult(True, None, self.engine)


_scanner: Scanner | None = None


def get_scanner() -> Scanner:
    global _scanner
    if _scanner is None and settings.SCAN_BYPASS_LOCAL:
        _scanner = SkippedScanner()
    if _scanner is None:
        _scanner = ClamdScanner(
            settings.CLAMD_HOST, settings.CLAMD_PORT, settings.CLAMD_TIMEOUT_SECONDS
        )
    return _scanner


def set_scanner(scanner: Scanner | None) -> None:
    """Replace the scanner (tests); None makes the next call build it from settings."""
    global _scanner
    _scanner = scanner
