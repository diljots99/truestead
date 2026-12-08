"""T029: the clamd INSTREAM client against an in-process fake daemon."""

from __future__ import annotations

import socket
import struct
import threading
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from pfm.documents.infrastructure import scanner as sc
from pfm.documents.infrastructure.scanner import ClamdScanner, ScannerUnavailable


class FakeClamd:
    """Listens on a free local port; `reply` decides the answer from the streamed bytes."""

    def __init__(self, reply: Callable[[bytes], bytes]) -> None:
        self.reply = reply
        self.received = b""
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(1)
        self.port = self.server.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        conn, _ = self.server.accept()
        with conn:
            buf = b""
            while not buf.startswith(b"zINSTREAM\0") or len(buf) < 10:
                buf += conn.recv(4096)
            buf = buf[10:]
            data = b""
            while True:
                while len(buf) < 4:
                    buf += conn.recv(65536)
                size = struct.unpack("!I", buf[:4])[0]
                buf = buf[4:]
                if size == 0:
                    break
                while len(buf) < size:
                    buf += conn.recv(65536)
                data += buf[:size]
                buf = buf[size:]
            self.received = data
            conn.sendall(self.reply(data))

    def close(self) -> None:
        self.server.close()


@pytest.fixture
def daemon(request: pytest.FixtureRequest) -> Iterator[Callable[[bytes], FakeClamd]]:
    made: list[FakeClamd] = []

    def make(reply: bytes) -> FakeClamd:
        d = FakeClamd(lambda _data: reply)
        made.append(d)
        return d

    yield make
    for d in made:
        d.close()


def client(port: int) -> ClamdScanner:
    return ClamdScanner("127.0.0.1", port, 5)


def test_a_clean_verdict(daemon: Callable[[bytes], FakeClamd]) -> None:
    d = daemon(b"stream: OK\0")
    result = client(d.port).scan(b"hello")
    assert result.clean and result.signature is None and result.engine == "clamav"
    assert d.received == b"hello"


def test_an_infected_verdict_names_the_signature(daemon: Callable[[bytes], FakeClamd]) -> None:
    d = daemon(b"stream: Win.Test.EICAR_HDB-1 FOUND\0")
    result = client(d.port).scan(b"x")
    assert not result.clean and result.signature == "Win.Test.EICAR_HDB-1"


def test_a_stream_larger_than_the_chunk_is_sent_whole(
    daemon: Callable[[bytes], FakeClamd],
) -> None:
    payload = b"a" * (sc.CHUNK * 2 + 123)
    d = daemon(b"stream: OK\0")
    assert client(d.port).scan(payload).clean
    assert d.received == payload


def test_an_unexpected_answer_is_unavailable(daemon: Callable[[bytes], FakeClamd]) -> None:
    d = daemon(b"INSTREAM size limit exceeded. ERROR\0")
    with pytest.raises(ScannerUnavailable):
        client(d.port).scan(b"x")


def test_a_refused_connection_is_unavailable() -> None:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # nothing listens here now
    with pytest.raises(ScannerUnavailable):
        client(port).scan(b"x")


def test_a_timeout_is_unavailable() -> None:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)  # accepts the connection but never answers
    scanner = ClamdScanner("127.0.0.1", s.getsockname()[1], 0.2)
    with pytest.raises(ScannerUnavailable):
        scanner.scan(b"x")
    s.close()


def test_no_configured_host_fails_closed() -> None:
    with pytest.raises(ScannerUnavailable):
        ClamdScanner("", 3310, 1).scan(b"x")


def test_the_factory_builds_from_settings_and_can_be_replaced(settings: Any) -> None:
    settings.SCAN_BYPASS_LOCAL = False
    sc.set_scanner(None)
    assert isinstance(sc.get_scanner(), ClamdScanner)
    fake = sc.FakeScanner()
    sc.set_scanner(fake)
    assert sc.get_scanner() is fake


def test_the_fake_scanner_flags_eicar_and_can_be_down() -> None:
    fake = sc.FakeScanner()
    assert fake.scan(b"fine").clean
    assert fake.scan(b"x" + sc.EICAR).signature == "Eicar-Test-Signature"
    with pytest.raises(ScannerUnavailable):
        sc.FakeScanner(down=True).scan(b"x")


def test_the_local_bypass_passes_files_only_when_it_is_switched_on(settings: Any) -> None:
    sc.set_scanner(None)
    settings.SCAN_BYPASS_LOCAL = True
    try:
        scanner = sc.get_scanner()
        assert isinstance(scanner, sc.SkippedScanner)
        assert scanner.scan(b"anything").clean
        assert scanner.engine == "skipped-local"
    finally:
        sc.set_scanner(None)
    settings.SCAN_BYPASS_LOCAL = False
    try:
        assert isinstance(sc.get_scanner(), ClamdScanner)
    finally:
        sc.set_scanner(None)
