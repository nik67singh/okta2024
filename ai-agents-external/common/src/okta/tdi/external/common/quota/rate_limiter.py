import asyncio
import math
import time

from async_lru import alru_cache
from glide import GlideClient
from glide_shared import Batch, ExpirySet, ExpiryType

from okta.tdi.external.common.cache.client import glide_client
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import check_true, safe_len, safe_clip, not_none, safe_float, logger, safe_int

log = logger(__name__)


class RateLimiter:

    def __init__(self, rps: float, burst: int):
        """
        :param rps: requests per second
        :param burst: burst size (max tokens in bucket).
        """
        check_true(rps > 0, f"RPS must be positive, got {rps}")
        check_true(burst > 0, f"Burst must be positive, got {burst}")
        self.__rps = rps
        self.__burst = burst

    @property
    def rps(self):
        return self.__rps

    @property
    def burst(self):
        return self.__burst

    async def log_stat(self, name: str | None = None):
        raise NotImplementedError("log_stat() must be implemented by subclasses")

    async def is_allowed(self, name: str | None = None) -> bool:
        """
        Check if a request is allowed at the current time according to the rate limit.
        This method should be implemented by subclasses to provide the actual rate limiting logic.
        """
        raise NotImplementedError("is_allowed() must be implemented by subclasses")

    async def until_allowed(self, timeout: float | None = None, name: str | None = None):
        """
        Wait until a request is allowed according to the rate limit.
        This method should be implemented by subclasses to provide the actual waiting logic.
        """
        raise NotImplementedError("until_allowed() must be implemented by subclasses")


class ValkeyRateLimiter(RateLimiter):

    def __init__(self, rps: float, burst: int, bucket_name: str, client: GlideClient,
                 buffer_size: int | None = None, ttl_seconds: int | None = None):
        """
        :param bucket_name: the name of the token bucket to use for rate limiting, add the namespace prefix to the bucket name if needed.
        :param buffer_size: the number of tokens to try to get in one call, if None or not positive, then it will be 1, capped to burst size.
        """
        super().__init__(rps, burst)
        check_true(safe_len(bucket_name) > 0, "Missing token bucket name")
        self.__eps = 1e-9  # precision of comparing RPS to zero, ~ 1 per 30 years
        self.__client = client
        self.__bucket_name = bucket_name
        self.__buffer_size = safe_clip(buffer_size, 1, burst, default=1)
        self.__buffered_tokens = 0
        self.__ttl_seconds = None if ttl_seconds is None else safe_clip(ttl_seconds, lower=1)

    def __now_available(self, t: float) -> int:
        """
        :return: how many tokens would be available in the bucket at 'now' moment of time if no requests were made since time 't'
        """
        return max(0, math.floor((time.time() - t) * self.rps))

    def __full_before_now(self) -> float:
        """
        :return: calculates time before 'now' when the bucket would be full if no requests were made
        """
        refill_time = self.burst / self.rps if self.rps > self.__eps else self.burst / self.__eps
        return max(0.0, time.time() - refill_time)

    def __time_cost(self, n: int) -> float:
        """
        :return: time cost to get/refill n tokens, for ~zero RPS, time cost is infinite, capped to 1 / eps
        """
        return n / self.rps if self.rps > self.__eps else n / self.__eps

    async def __adjusted_bucket_time(self, key: str) -> float:
        bucket_time = await self.__client.get(key)
        bucket_time = float(bucket_time.decode("utf-8")) if bucket_time is not None else None
        was_full_at = self.__full_before_now()
        # automated error-correction logic:
        # - if bucket has not been initialized, then it is a new full bucket
        # - if bucket last checked long time ago, then limit it to the time when the bucket would be full
        return safe_clip(bucket_time, lower=was_full_at, upper=None, default=was_full_at)

    async def __try_get(self, n: int, is_exact=False, name: str | None = None) -> int:
        if n <= 0:
            return 0
        key = f"{self.__bucket_name}:{name}" if safe_len(name) > 0 else self.__bucket_name
        await self.__client.watch([key])
        bucket_time = await self.__adjusted_bucket_time(key)
        allowed = min(self.__now_available(bucket_time), n)
        if allowed <= 0 or (is_exact and allowed < n):
            await self.__client.unwatch()
            return 0
        bucket_time += self.__time_cost(allowed)
        response = await self.__client.exec(
            Batch(is_atomic=True).set(
                key, str(bucket_time),
                expiry=None if self.__ttl_seconds is None else ExpirySet(ExpiryType.SEC, self.__ttl_seconds)
            ),
            raise_on_error=True
        )
        # optimistic lock failed if result is None, means someone else updated the bucket
        return 0 if response is None else allowed

    async def log_stat(self, name: str | None = None):
        key = f"{self.__bucket_name}:{name}" if safe_len(name) > 0 else self.__bucket_name
        bucket_time = await self.__adjusted_bucket_time(key)
        allowed = self.__now_available(bucket_time)
        if allowed <= 0:
            log.info(f"Rate limit exceeded for {key}, "
                     f"next available token in {bucket_time + self.__time_cost(1) - time.time():.3f} seconds")
        else:
            log.info(f"Rate limit has not been reached for {key}, has {allowed} tokens available")

    async def is_allowed(self, name: str | None = None) -> bool:
        if self.__buffered_tokens == 0:
            self.__buffered_tokens = await self.__try_get(self.__buffer_size, name=name)
        if self.__buffered_tokens == 0:
            return False
        self.__buffered_tokens -= 1
        return True

    async def until_allowed(self, timeout: float | None = None, name: str | None = None) -> bool:
        if self.rps <= self.__eps:
            return False  # RPS is too small, not allowed to make any request
        min_wait = self.__time_cost(1)
        time_limit = time.time() + timeout if timeout is not None and timeout > 0 else None
        awaited = await self.is_allowed(name=name)
        while not awaited and (time_limit is None or time.time() < time_limit):
            sleep_time = min_wait if timeout is None else min(time_limit - time.time(), min_wait)
            if sleep_time > 0:
                await asyncio.sleep(sleep_time)
            awaited = await self.is_allowed(name=name)
        return awaited


@alru_cache(maxsize=1)
async def rate_limiter_glide_client() -> GlideClient:
    """
    rate limiter client is a separate instance from general cache client
    """
    return await glide_client(
        not_none(Env.current().cache_uri, "Missing cache URI for rate limiter")
    )


@alru_cache(maxsize=1)
async def anon_rate_limiter() -> ValkeyRateLimiter:
    bucket_name = "app_quota:anon_rate"
    default_burst = 20
    default_rps = default_burst / (24 * 3600)  # default burst request over 1 day
    rps_and_burst = None if Env.current().anon_rate is None else Env.current().anon_rate.split(",")
    if safe_len(rps_and_burst) != 2:
        log.warning(f"Invalid anon rate settings, will use default: {Env.current().anon_rate}")
        rps = default_rps
        burst = default_burst
    else:
        rps = safe_float(rps_and_burst[0], default=default_rps)
        burst = safe_int(rps_and_burst[1], default=default_burst)
    log.info(f"Using anon rate limiter with rps={rps} and burst={burst}")
    return ValkeyRateLimiter(rps=rps, burst=burst, bucket_name=bucket_name,
                             client=await rate_limiter_glide_client(), buffer_size=1, ttl_seconds=24 * 3600)


@alru_cache(maxsize=1)
async def llm_rate_limiter() -> ValkeyRateLimiter:
    # From recent estimates there 10 users engaging with Okta support every minute (burst 50 per min),
    # that means 1 user/run avery 6 seconds, and we need about 5 llm calls per run, so RPS will be 5/6 calls per second,
    # with burst 50 runs per minute, which is (5 llm calls per run) is 250 calls per minute, which is 25/6 per second.
    # We will wrap those numbers up and for each pod/worker max rps will be 1 and burst will be 5.
    bucket_name = "app_quota:llm_rate"
    default_burst = 5
    default_rps = 1
    rps_and_burst = None if Env.current().llm_rate is None else Env.current().llm_rate.split(",")
    if safe_len(rps_and_burst) != 2:
        log.warning(f"Invalid llm rate settings, will use default: {Env.current().llm_rate}")
        rps = default_rps
        burst = default_burst
    else:
        rps = safe_float(rps_and_burst[0], default=default_rps)
        burst = safe_int(rps_and_burst[1], default=default_burst)
    log.info(f"Using llm rate limiter with rps={rps} and burst={burst}")
    return ValkeyRateLimiter(rps=rps, burst=burst, bucket_name=bucket_name,
                             client=await rate_limiter_glide_client(), buffer_size=1)
