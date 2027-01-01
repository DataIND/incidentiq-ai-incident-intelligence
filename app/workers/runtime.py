"""Bridges synchronous Celery tasks to the async application code."""

from collections.abc import Awaitable, Callable

from app.container import Container
from app.core.config import get_settings
from app.core.event_loop import run_async


def run(handler: Callable[[Container], Awaitable[None]]) -> None:
    """Run one handler on a fresh event loop with its own, unpooled connections."""

    async def _main() -> None:
        container = Container(get_settings(), pooled=False)
        try:
            await handler(container)
        finally:
            await container.aclose()

    run_async(_main())
