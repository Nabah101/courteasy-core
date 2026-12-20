import asyncio

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine


def test_round_trip(empty_database):
    async def tables():
        engine = create_async_engine(empty_database)
        async with engine.connect() as connection:
            names = await connection.run_sync(lambda conn: inspect(conn).get_table_names())
        await engine.dispose()
        return set(names) - {"alembic_version"}

    config = Config("alembic.ini")
    expected = {"users", "courts", "bookings", "participants"}
    assert not asyncio.run(tables())
    command.upgrade(config, "head")
    assert asyncio.run(tables()) == expected
    command.downgrade(config, "base")
    assert not asyncio.run(tables())
    command.upgrade(config, "head")
    assert asyncio.run(tables()) == expected
    command.check(config)
