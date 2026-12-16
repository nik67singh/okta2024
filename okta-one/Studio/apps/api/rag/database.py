import os

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from config import RAG_DATABASE_URL, USE_LOCAL_DB

_rag_connect_args = {
    "command_timeout": 60,
    "server_settings": {
        "application_name": "ai-studio-api-rag",
    },
}
if not USE_LOCAL_DB or os.getenv("LOCAL_RAG_DB_SSL", "false").lower() == "true":
    _rag_connect_args["ssl"] = "require"

# Only create the engine when RAG_DATABASE_URL is fully configured.
# When the RAG DB is not set up (e.g. alpha / demo environments), all RAG
# features degrade gracefully instead of crashing at request time.
_RAG_DB_AVAILABLE = bool(
    RAG_DATABASE_URL
    and not RAG_DATABASE_URL.startswith("postgresql+asyncpg://:@")
    and "None" not in RAG_DATABASE_URL
)

if _RAG_DB_AVAILABLE:
    rag_engine = create_async_engine(
        RAG_DATABASE_URL,
        echo=os.getenv("DEBUG", "false").lower() == "true",
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
        pool_recycle=3600,
        connect_args=_rag_connect_args,
    )
    RagSessionLocal = sessionmaker(rag_engine, class_=AsyncSession, expire_on_commit=False)
else:
    rag_engine = None
    RagSessionLocal = None


async def get_rag_db():
    if RagSessionLocal is None:
        # RAG DB not configured — callers should check _RAG_DB_AVAILABLE
        # before calling this; routes guard with a 503.
        yield None
        return
    async with RagSessionLocal() as session:
        yield session
