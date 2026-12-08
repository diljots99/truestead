"""Short-lived lookup memo for one bulk operation (for example posting a whole statement).

Inside `with memo.scope():` a lookup wrapped in `remember(key, compute)` runs once per key. Outside
a scope `remember` just computes, so ordinary requests behave exactly as before. A scope belongs to
one operation and one transaction: never keep one open across a request or share it between
threads. Only read data the operation itself cannot change (the household, account rows, locks).
"""

from __future__ import annotations

import contextvars
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, TypeVar

T = TypeVar("T")
_store: contextvars.ContextVar[dict[Any, Any] | None] = contextvars.ContextVar(
    "memo_store", default=None
)


@contextmanager
def scope() -> Iterator[None]:
    """Open a memo scope; a nested scope joins the outer one."""
    if _store.get() is not None:
        yield
        return
    token = _store.set({})
    try:
        yield
    finally:
        _store.reset(token)


def remember(key: Any, compute: Callable[[], T]) -> T:
    """The value for `key`: computed once per scope, computed every time outside a scope."""
    store = _store.get()
    if store is None:
        return compute()
    if key not in store:
        store[key] = compute()
    return store[key]  # type: ignore[no-any-return]
