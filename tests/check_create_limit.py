import asyncio
from collections import Counter
from time import perf_counter
from urllib import response

import httpx


TOTAL_REQUESTS = 200
URL = "http://127.0.0.1:8001/links"


async def main() -> None:
    limits = httpx.Limits(max_connections=TOTAL_REQUESTS)

    async with httpx.AsyncClient(limits=limits, timeout=30, trust_env=False) as client:
        start = asyncio.Event()

        async def create_link() -> int | str:
            await start.wait()
            try:
                response = await client.post(
                    URL,
                    json={"destination_url": "https://example.com/"},
                )
                
                if response.status_code == 503:
                    return f"503: {response.text[:160]}"
                return response.status_code
            except httpx.RequestError as error:
                return type(error).__name__

        tasks = [asyncio.create_task(create_link()) for _ in range(TOTAL_REQUESTS)]
        await asyncio.sleep(0)  # Let the tasks reach the starting gate.

        started_at = perf_counter()
        start.set()
        results = await asyncio.gather(*tasks)
        elapsed = perf_counter() - started_at

    counts = Counter(results)
    print("Results:", dict(counts))
    print(f"Elapsed: {elapsed:.2f} seconds")

    assert elapsed < 60, "The run crossed the 60-second window. Retry from an empty window."
    assert counts == {201: 20, 429: 180}, "The response counts differ from the expected limit."
    print("PASS: exactly 20 of 200 requests created links.")


if __name__ == "__main__":
    asyncio.run(main())