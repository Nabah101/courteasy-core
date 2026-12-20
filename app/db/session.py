from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    database_url: str = Field(pattern=r"^postgresql\+asyncpg://")
    secret_key: str = Field(min_length=32, repr=False)
    cookie_secure: bool = True


settings = Settings()
engine = create_async_engine(settings.database_url, hide_parameters=True)
sessions = async_sessionmaker(engine, expire_on_commit=False)


async def session():
    async with sessions() as db:
        yield db
