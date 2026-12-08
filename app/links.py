from datetime import datetime, timedelta, timezone
from random import randint
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import AwareDatetime, BaseModel, Field, HttpUrl, field_validator
from redis.exceptions import RedisError
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.base62 import encode_base62
from app.cache import redis_client
from app.database import engine
from app.id_allocator import id_allocator
from app.models import Link
from fastapi import Depends
from app.rate_limit import enforce_create_limit

import json
import logging
from uuid import uuid4

from arq.connections import ArqRedis
from fastapi import BackgroundTasks

from app.worker import QUEUE_NAME, REDIS_SETTINGS

router = APIRouter()
logger = logging.getLogger(__name__)

click_queue = ArqRedis(
    host=REDIS_SETTINGS.host,
    port=REDIS_SETTINGS.port,
    db=REDIS_SETTINGS.database,
    socket_connect_timeout=1,
    socket_timeout=1,
)

async def queue_click(link_id: int) -> None:
    event_id = str(uuid4())

    try:
        await click_queue.enqueue_job(
            "record_click",
            link_id,
            event_id,
            _job_id=event_id,
            _queue_name=QUEUE_NAME,
        )
    except (RedisError, OSError):
        logger.warning("Could not queue click for link %s", link_id)

RESERVED_CODES = {"health", "docs", "redoc", "links", "stats", "openapi.json"}
MISSING_LINK = "__missing__"
NEGATIVE_TTL_SECONDS = 5

class LinkCreate(BaseModel):
    destination_url: HttpUrl
    alias: Annotated[
        str,
        Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"),
    ] | None = None
    expires_at: AwareDatetime | None = None

    @field_validator("expires_at")
    @classmethod
    def expiry_must_be_in_future(cls, value: datetime | None) -> datetime | None:
        if value is not None and value <= datetime.now(timezone.utc):
            raise ValueError("Expiry time must be in the future.")
        return value


class LinkResponse(BaseModel):
    code: str
    short_url: str
    destination_url: str

class LinkStats(BaseModel):
    code: str
    click_count: int


def cache_deadline(ttl_seconds: int, expires_at: datetime | None) -> int:
    """Return a Redis expiry timestamp capped at the link's own deadline."""
    deadline = int(datetime.now(timezone.utc).timestamp()) + ttl_seconds
    if expires_at is not None:
        deadline = min(deadline, int(expires_at.timestamp()))
    return deadline


@router.post("/links", response_model=LinkResponse, status_code=201,dependencies=[Depends(enforce_create_limit)],)
async def create_link(data: LinkCreate, request: Request) -> LinkResponse:
    if data.alias in RESERVED_CODES:
        raise HTTPException(status_code=409, detail="That alias is reserved.")

    destination = str(data.destination_url)
    expires_at = data.expires_at or (
        datetime.now(timezone.utc) + timedelta(minutes=10)
    )

    while True:
        link_id = await id_allocator.next_id()
        code = data.alias if data.alias is not None else encode_base62(link_id)

        if code in RESERVED_CODES:
            continue

        statement = (
            insert(Link)
            .values(
                id=link_id,
                code=code,
                destination_url=destination,
                expires_at=expires_at,
            )
            .on_conflict_do_nothing(index_elements=[Link.code])
            .returning(Link.code)
        )

        async with engine.begin() as connection:
            result = await connection.execute(statement)
            saved_code = result.scalar_one_or_none()

        if saved_code is not None:
            break

        if data.alias is not None:
            raise HTTPException(status_code=409, detail="That alias is already in use.")

    # The database commit succeeded. Replace any cached "missing" result.
    cache_key = f"shortener:link:{saved_code}"
    try:
        await redis_client.set(
            cache_key,
            destination,
            xx=True,
            exat=cache_deadline(NEGATIVE_TTL_SECONDS, expires_at),
        )
    except RedisError:
        # The link is already saved and can be served from PostgreSQL.
        pass

    return LinkResponse(
        code=saved_code,
        short_url=f"{str(request.base_url).rstrip('/')}/{saved_code}",
        destination_url=destination,
    )

@router.get("/stats/{code}", response_model=LinkStats)
async def get_link_stats(code: str) -> LinkStats:
    statement = select(Link.code, Link.click_count).where(Link.code == code)

    async with engine.connect() as connection:
        row = (await connection.execute(statement)).one_or_none()

    if row is None:
        raise HTTPException(status_code=404, detail="Link not found.")

    return LinkStats(code=row.code, click_count=row.click_count)

@router.get("/{code}", response_class=RedirectResponse, status_code=302)
async def redirect_link(
    code: str,
    background_tasks: BackgroundTasks,
) -> RedirectResponse:
    cache_key = f"shortener:link:v2:{code}"
    cache_status = "MISS"

    try:
        cached = await redis_client.get(cache_key)
    except RedisError:
        cached = None
        cache_status = "BYPASS"

    if cached == MISSING_LINK:
        raise HTTPException(
            status_code=404,
            detail="Link not found or expired.",
            headers={"X-Cache": "NEGATIVE-HIT", "Cache-Control": "no-store"},
        )

    if cached is not None:
        link = json.loads(cached)
        link_id = link["id"]
        destination = link["url"]
        cache_status = "HIT"
    else:
        statement = select(Link.id, Link.destination_url, Link.expires_at).where(
            Link.code == code,
            or_(Link.expires_at.is_(None), Link.expires_at > func.now()),
        )

        async with engine.connect() as connection:
            row = (await connection.execute(statement)).one_or_none()

        if row is None:
            if cache_status == "MISS":
                try:
                    await redis_client.set(
                        cache_key, MISSING_LINK, ex=NEGATIVE_TTL_SECONDS, nx=True
                    )
                except RedisError:
                    cache_status = "BYPASS"

            raise HTTPException(
                status_code=404,
                detail="Link not found or expired.",
                headers={"X-Cache": cache_status, "Cache-Control": "no-store"},
            )

        link_id, destination, expires_at = row

        if cache_status == "MISS":
            try:
                await redis_client.set(
                    cache_key,
                    json.dumps({"id": link_id, "url": destination}),
                    exat=cache_deadline(randint(45, 60), expires_at),
                )
            except RedisError:
                cache_status = "BYPASS"

    background_tasks.add_task(queue_click, link_id)

    return RedirectResponse(
        url=destination,
        status_code=302,
        headers={"Cache-Control": "no-store", "X-Cache": cache_status},
        background=background_tasks,
    )