import asyncio

from redis.asyncio import Redis

from redis.asyncio import BlockingConnectionPool, Redis

redis_pool = BlockingConnectionPool.from_url(
    "redis://127.0.0.1:6379/0",
    max_connections=32,
    timeout=5,
    decode_responses=True,
)

redis_client = Redis.from_pool(redis_pool)

async def check_cache() -> None:
    key = "shortener:test:connection"
    try:
        await redis_client.set(key, "hello from Redis", ex=30)
        print("Value:", await redis_client.get(key))
        print("Seconds remaining:", await redis_client.ttl(key))
    finally:
        await redis_client.aclose()


if __name__ == "__main__":
    asyncio.run(check_cache())