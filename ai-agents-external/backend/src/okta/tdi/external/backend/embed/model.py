import asyncio
from functools import lru_cache
from typing import Iterable

from sentence_transformers import SentenceTransformer

from okta.tdi.external.common.env import Env

__EMBED_LOCK = asyncio.Lock()


@lru_cache(maxsize=1)
def embed_model():
    return SentenceTransformer(Env.current().embedding_model, local_files_only=True)


def blocking_embed_sentence(text: str | list[str]) -> list[float] | list[list[float]]:
    return embed_model().encode(text, show_progress_bar=False).tolist()


async def embed_sentence(text: str | list[str]) -> list[float] | list[list[float]]:
    # embedding models are not thread-safe and have blocking calls, the good thing such embedding model is 1:1 with agent graph,
    # but because it is run from async context it must be run in a separate thread to avoid blocking the event loop,
    # also to prevent another coroutine comes here and calls the same model instance in another thread need to sync it with an async lock,
    # as result at each moment of time only one coroutine will call the embedding model using a thread to wrap a blocking call.
    async with __EMBED_LOCK:
        return await asyncio.to_thread(blocking_embed_sentence, text)


async def embed_iterator(iterable: Iterable[str], only_vectors=False, batch_size=128, output_batch=True):
    batch = []
    for it in iterable:
        batch.append(it)
        if len(batch) >= batch_size:
            emb_batch = await embed_sentence(batch)
            if output_batch:
                yield emb_batch if only_vectors else list(zip(batch, emb_batch))
            else:
                for i, emb in enumerate(emb_batch):
                    yield emb if only_vectors else (batch[i], emb)
            batch.clear()
    if len(batch) > 0:
        emb_batch = await embed_sentence(batch)
        if output_batch:
            yield emb_batch if only_vectors else list(zip(batch, emb_batch))
        else:
            for i, emb in enumerate(emb_batch):
                yield emb if only_vectors else (batch[i], emb)
