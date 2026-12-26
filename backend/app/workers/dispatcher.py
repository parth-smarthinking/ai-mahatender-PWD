"""The check for lost job messages, on its own.

    python -m app.workers.dispatcher           check every few seconds until stopped
    python -m app.workers.dispatcher --once    one check, e.g. from cron

The API process already does this while it runs (app/main.py); running it here as well is
safe. Use this where the API may be down while the worker must go on.
"""

import argparse
import asyncio
import contextlib

from app.core.config import get_settings
from app.core.db import dispose_engine, get_session_factory
from app.core.logging import configure_logging
from app.infrastructure.queue.celery_queue import publish
from app.modules.jobs.dispatch import dispatch_due, dispatch_forever


async def _main(once: bool) -> None:
    try:
        if once:
            print(await dispatch_due(get_session_factory(), publish), "messages sent")
        else:
            every = get_settings().job_dispatch_seconds or 15
            await dispatch_forever(get_session_factory(), publish, every)
    finally:
        await dispose_engine()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Send lost job messages again")
    parser.add_argument("--once", action="store_true")
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(_main(parser.parse_args().once))
