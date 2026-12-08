from uuid import uuid4

from fastapi import HTTPException, Request
from redis.exceptions import RedisError

from app.cache import redis_client


CREATE_LIMIT = 20
WINDOW_MS = 60_000

SLIDING_WINDOW = """
local key = KEYS[1]
local limit = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local request_id = ARGV[3]

local clock = redis.call('TIME')
local now_ms = tonumber(clock[1]) * 1000 + math.floor(tonumber(clock[2]) / 1000)

redis.call('ZREMRANGEBYSCORE', key, '-inf', now_ms - window_ms)

if redis.call('ZCARD', key) >= limit then
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local wait_ms = tonumber(oldest[2]) + window_ms - now_ms
    return math.ceil(wait_ms / 1000)
end

redis.call('ZADD', key, now_ms, request_id)
redis.call('PEXPIRE', key, window_ms)
return 0
"""


async def enforce_create_limit(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    key = f"shortener:limit:create:{client_ip}"

    try:
        retry_after = await redis_client.eval(
            SLIDING_WINDOW, 1, key, CREATE_LIMIT, WINDOW_MS, uuid4().hex
        )
    except RedisError as exc:
        print(f"Rate limiter Redis error: {type(exc).__name__}: {exc}", flush=True)
        raise HTTPException(
            status_code=503,
            detail="Link creation is temporarily unavailable.",
        ) from exc

    if retry_after > 0:
        raise HTTPException(
            status_code=429,
            detail="Link creation limit reached.",
            headers={"Retry-After": str(retry_after)},
        )