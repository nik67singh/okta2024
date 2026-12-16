"""Preserve task cancellation through the pinned dependencies' timed awaits."""

import hashlib
import importlib
from pathlib import Path

PATCHES = {
    "sqlalchemy.util.queue": (
        "18555962659ff3a7a34d0c126adc3b50e84360d286cc816d4c3054d136a73c5f",
        """            if timeout is not None:
                return self.await_(
                    asyncio.wait_for(self._queue.get(), timeout)
                )""",
        """            if timeout is not None:
                if timeout <= 0:
                    return self.await_(
                        asyncio.wait_for(self._queue.get(), timeout)
                    )

                async def get_with_timeout():
                    async with asyncio.timeout(timeout):
                        return await self._queue.get()

                return self.await_(get_with_timeout())""",
    ),
    "aiocache.base": (
        "3fd5f83388d363baeadf3c130d56bcfd43b499f3acb108e99f33e868d8b14e39",
        """            return await asyncio.wait_for(func(self, *args, **kwargs), timeout)""",
        """            if timeout < 0:
                return await asyncio.wait_for(func(self, *args, **kwargs), timeout)
            async with asyncio.timeout(timeout):
                return await func(self, *args, **kwargs)""",
    ),
}


def apply():
    pending = {}
    for name, (digest, before, after) in PATCHES.items():
        path = Path(importlib.import_module(name).__file__)
        source = path.read_text()
        if hashlib.sha256(source.encode()).hexdigest() != digest or source.count(before) != 1:
            raise RuntimeError(f"Cancellation patch requires review of changed {name}")
        result = source.replace(before, after, 1)
        compile(result, str(path), "exec")
        pending[path] = result
    for path, result in pending.items():
        path.write_text(result)


if __name__ == "__main__":
    apply()
