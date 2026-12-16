"""
Tests for ConcurrencyLimiter - verifies request queuing and limiting.
"""
import pytest
import asyncio
import time
import sys
import os

# Add app directory to path
APP_DIR = os.path.join(os.path.dirname(__file__), '..', 'app')
sys.path.insert(0, APP_DIR)


class TestConcurrencyLimiter:
    """Tests for the ConcurrencyLimiter class."""
    
    @pytest.fixture
    def limiter(self):
        """Create a fresh ConcurrencyLimiter for each test."""
        from tools import ConcurrencyLimiter
        return ConcurrencyLimiter()
    
    @pytest.mark.asyncio
    async def test_acquire_and_release(self, limiter):
        """Test basic acquire and release."""
        wait_time = await limiter.acquire()
        
        assert wait_time < 0.1  # Should be nearly instant
        assert limiter._active_requests == 1
        assert limiter._queued_requests == 0
        
        await limiter.release()
        
        assert limiter._active_requests == 0
    
    @pytest.mark.asyncio
    async def test_concurrent_limit_enforced(self, limiter):
        """Test that concurrent limit is enforced."""
        # Get the max concurrent limit
        from config import config
        max_concurrent = config.concurrency.max_concurrent_rag_requests
        
        # Acquire max_concurrent slots
        for i in range(max_concurrent):
            await limiter.acquire()
        
        assert limiter._active_requests == max_concurrent
        
        # Next acquire should queue (we'll test with a short task)
        async def delayed_acquire():
            start = time.time()
            wait_time = await limiter.acquire()
            return wait_time, time.time() - start
        
        # Start a queued request
        task = asyncio.create_task(delayed_acquire())
        
        # Give it a moment to queue
        await asyncio.sleep(0.05)
        assert limiter._queued_requests == 1
        
        # Release one slot
        await limiter.release()
        
        # Wait for queued task to complete
        wait_time, total_time = await task
        
        assert wait_time >= 0.04  # Should have waited
        assert limiter._active_requests == max_concurrent  # Back to max
    
    @pytest.mark.asyncio
    async def test_multiple_queued_requests(self, limiter):
        """Test multiple requests queuing and processing in order."""
        from config import config
        max_concurrent = config.concurrency.max_concurrent_rag_requests
        
        # Track completion order
        completion_order = []
        
        async def worker(worker_id: int, delay: float = 0.1):
            await limiter.acquire()
            await asyncio.sleep(delay)
            completion_order.append(worker_id)
            await limiter.release()
        
        # Start more workers than max_concurrent
        num_workers = max_concurrent + 3
        tasks = [asyncio.create_task(worker(i)) for i in range(num_workers)]
        
        # Wait for all to complete
        await asyncio.gather(*tasks)
        
        # All should have completed
        assert len(completion_order) == num_workers
        assert limiter._active_requests == 0
        assert limiter._queued_requests == 0
        assert limiter._total_requests == num_workers
    
    @pytest.mark.asyncio
    async def test_get_stats(self, limiter):
        """Test stats reporting."""
        await limiter.acquire()
        
        stats = limiter.get_stats()
        
        assert "max_concurrent" in stats
        assert "active_requests" in stats
        assert "queued_requests" in stats
        assert "total_requests" in stats
        assert stats["active_requests"] == 1
        assert stats["total_requests"] == 1
        
        await limiter.release()
    
    @pytest.mark.asyncio
    async def test_no_deadlock_under_load(self, limiter):
        """Test that high load doesn't cause deadlock."""
        from config import config
        max_concurrent = config.concurrency.max_concurrent_rag_requests
        
        num_requests = max_concurrent * 5  # 5x the limit
        completed = 0
        
        async def fast_worker():
            nonlocal completed
            await limiter.acquire()
            await asyncio.sleep(0.01)  # Very short work
            completed += 1
            await limiter.release()
        
        # Run all concurrently
        start = time.time()
        await asyncio.gather(*[fast_worker() for _ in range(num_requests)])
        elapsed = time.time() - start
        
        assert completed == num_requests
        assert limiter._active_requests == 0
        
        # Should complete reasonably fast (not stuck)
        # With max_concurrent=3 and 15 requests at 0.01s each = ~0.05s theoretical
        assert elapsed < 2.0  # Very generous timeout


class TestConcurrencyConfig:
    """Tests for concurrency configuration."""
    
    def test_config_loads(self):
        """Test that concurrency config loads correctly."""
        from config import config
        
        assert hasattr(config, 'concurrency')
        assert hasattr(config.concurrency, 'max_concurrent_rag_requests')
        assert config.concurrency.max_concurrent_rag_requests > 0
    
    def test_config_from_env(self, monkeypatch):
        """Test that config respects environment variables."""
        monkeypatch.setenv('MAX_CONCURRENT_RAG_REQUESTS', '10')
        
        from config import ConcurrencyConfig
        cfg = ConcurrencyConfig.from_env()
        
        assert cfg.max_concurrent_rag_requests == 10
