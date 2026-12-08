import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, text
from sqlalchemy.ext.asyncio import create_async_engine

project_root = Path(__file__).resolve().parent.parent
load_dotenv(project_root / ".env")

database_url = URL.create(
    drivername="postgresql+asyncpg",
    username=os.environ["DB_USER"],
    password=os.environ["DB_PASSWORD"],
    host=os.environ["DB_HOST"],
    port=int(os.environ["DB_PORT"]),
    database=os.environ["DB_NAME"],
)

engine = create_async_engine(database_url, pool_pre_ping=True)


async def check_connection() -> None:
    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                text("SELECT current_user, current_database(), inet_server_port()")
            )
            user, database, port = result.one()
            print(f"Connected as {user} to {database} on port {port}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(check_connection())