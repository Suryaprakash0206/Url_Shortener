import asyncio
import sys
from arq import create_pool
from arq.connections import RedisSettings
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.database import engine
from app.models import Link, ProcessedClick

REDIS_SETTINGS = RedisSettings(host="127.0.0.1", port=6379)
QUEUE_NAME = "shortener:queue:clicks"


async def record_click(ctx, link_id: int, event_id: str) -> None:
    async with engine.begin() as connection:
        link = await connection.scalar(
            select(Link.id).where(Link.id == link_id).with_for_update()
        )
        if link is None:
            return  # Cleanup already removed this link.

        statement = (
            insert(ProcessedClick)
            .values(event_id=UUID(event_id), link_id=link_id)
            .on_conflict_do_nothing(index_elements=[ProcessedClick.event_id])
            .returning(ProcessedClick.event_id)
        )
        recorded = await connection.scalar(statement)

        if recorded is None:
            print(f"Skipped duplicate event {event_id}", flush=True)
            return

        await connection.execute(
            update(Link)
            .where(Link.id == link_id)
            .values(click_count=Link.click_count + 1)
        )

    print(f"Counted one click for link {link_id}", flush=True)


class WorkerSettings:
    functions = [record_click]
    redis_settings = REDIS_SETTINGS
    queue_name = QUEUE_NAME
    # handle_signals = False

async def send_test_click() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m app.worker SHORT_CODE")

    code = sys.argv[1]
    try:
        async with engine.connect() as connection:
            link_id = await connection.scalar(
                select(Link.id).where(Link.code == code)
            )
    finally:
        await engine.dispose()

    if link_id is None:
        raise SystemExit(f"No link found for code: {code}")

    event_id = str(uuid4())
    queue = await create_pool(REDIS_SETTINGS)
    try:
        for _ in range(2):
            await queue.enqueue_job(
                "record_click", link_id, event_id, _queue_name=QUEUE_NAME
            )
    finally:
        await queue.aclose()

    print(f"Queued two jobs for /{code} with event ID {event_id}")

if __name__ == "__main__":
    asyncio.run(send_test_click())