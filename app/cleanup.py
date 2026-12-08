import asyncio

from sqlalchemy import delete, func

from app.database import engine
from app.models import Link


async def delete_expired_links() -> None:
    statement = delete(Link).where(
        Link.expires_at.is_not(None),
        Link.expires_at <= func.now(),
    )

    try:
        async with engine.begin() as connection:
            result = await connection.execute(statement)

        print(f"Deleted {result.rowcount} expired link(s).")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(delete_expired_links())