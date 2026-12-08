import asyncio
import unittest

from app.database import engine
from app.id_allocator import IdAllocator, RANGE_SIZE

class IdAllocatorTest(unittest.IsolatedAsyncioTestCase):
    async def test_two_workers_allocate_unique_ids(self):
        self.addAsyncCleanup(engine.dispose)

        worker_a = IdAllocator()
        worker_b = IdAllocator()

        # Each worker requests enough IDs to cross a range boundary.
        count = RANGE_SIZE + 1
        ids_a, ids_b = await asyncio.gather(
            asyncio.gather(*(worker_a.next_id() for _ in range(count))),
            asyncio.gather(*(worker_b.next_id() for _ in range(count))),
        )

        all_ids = ids_a + ids_b
        self.assertEqual(len(set(all_ids)), 2 * count)
