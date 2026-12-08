"""A read-only memo scope: inside it, the same question is asked of the database once.

An analysis such as the optimizer's asks for one account's balance from many places (every loan
figure, health input and liquidity row). Wrap it in `read_scope()` and `cached()` answers repeats
from memory. Nothing outlives the block, so a write afterwards is never hidden; do not write the
data being cached from inside the block.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

_scope: ContextVar[dict[Hashable, Any] | None] = ContextVar("read_scope", default=None)


@contextmanager
def read_scope() -> Iterator[None]:
    token = _scope.set({})
    try:
        yield
    finally:
        _scope.reset(token)


def cached[T](key: Hashable, compute: Callable[[], T]) -> T:
    """`compute()` once per `key` inside a `read_scope()`; outside one, every time."""
    memo = _scope.get()
    if memo is None:
        return compute()
    if key not in memo:
        memo[key] = compute()
    return memo[key]  # type: ignore[no-any-return]
