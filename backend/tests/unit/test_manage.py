import pytest
from django.core import management
from django.core.servers.basehttp import WSGIServer

import manage


def test_the_development_server_queues_a_whole_page_of_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(WSGIServer, "request_queue_size", 10)
    monkeypatch.setattr(management, "execute_from_command_line", lambda argv: None)
    manage.main()
    assert WSGIServer.request_queue_size == 128
