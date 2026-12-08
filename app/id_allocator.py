import asyncio

from sqlalchemy import text

from app.database import engine


RANGE_SIZE = 1000


class IdAllocator:
    def __init__(self) -> None:
        self._next_id = 0
        self._end_exclusive = 0
        self._lock = asyncio.Lock()

    async def next_id(self) -> int:
        async with self._lock:
            if self._next_id == self._end_exclusive:
                async with engine.connect() as connection:
                    result = await connection.execute(
                        text("SELECT nextval('link_id_range_seq')")
                    )
                    start = result.scalar_one()

                self._next_id = start
                self._end_exclusive = start + RANGE_SIZE

            allocated_id = self._next_id
            self._next_id += 1
            return allocated_id


id_allocator = IdAllocator()