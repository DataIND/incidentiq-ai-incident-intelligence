"""Runs coroutines on an event loop that every database driver supports."""

import asyncio
import sys
from collections.abc import Callable, Coroutine
from typing import Any, TypeVar

T = TypeVar("T")


def _loop_factory() -> Callable[[], asyncio.AbstractEventLoop] | None:
    # psycopg, used by the LangGraph checkpointer, rejects Windows' default loop.
    return asyncio.SelectorEventLoop if sys.platform == "win32" else None


def run_async(main: Coroutine[Any, Any, T]) -> T:
    with asyncio.Runner(loop_factory=_loop_factory()) as runner:
        return runner.run(main)
