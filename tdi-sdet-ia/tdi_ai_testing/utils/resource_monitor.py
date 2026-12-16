"""
Resource Monitoring Utilities

Monitors system resources during sustained load tests to detect:
- Memory leaks
- CPU usage patterns
- Performance degradation over time
"""

import psutil
import time
import asyncio
import logging
import tracemalloc
import gc
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, asdict, field
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class ResourceSnapshot:
    """Snapshot of system resources at a point in time."""
    timestamp: float
    elapsed_seconds: float
    
    # CPU metrics
    cpu_percent: float
    cpu_count: int
    
    # Memory metrics
    memory_used_mb: float
    memory_percent: float
    memory_available_mb: float
    
    # Process metrics
    process_memory_mb: float
    process_cpu_percent: float
    
    # Python memory metrics (from tracemalloc)
    python_memory_mb: Optional[float] = None
    python_memory_blocks: Optional[int] = None
    python_peak_mb: Optional[float] = None
    
    # Garbage collection stats
    gc_collections: Dict[int, int] = field(default_factory=dict)
    gc_objects: int = 0
    
    # Performance metrics (if available)
    active_queries: int = 0
    total_completed: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)


class ResourceMonitor:
    """
    Monitor system resources during test execution.
    
    Useful for detecting:
    - Memory leaks (gradually increasing memory usage)
    - CPU saturation
    - Performance degradation over time
    - Python memory allocation patterns
    - Garbage collection behavior
    """
    
    def __init__(self, interval_seconds: int = 60, enable_tracemalloc: bool = True):
        """
        Initialize resource monitor.
        
        Args:
            interval_seconds: Time between resource snapshots
            enable_tracemalloc: Enable Python memory profiling with tracemalloc
        """
        self.interval = interval_seconds
        self.enable_tracemalloc = enable_tracemalloc
        self.snapshots: List[ResourceSnapshot] = []
        self.start_time: Optional[float] = None
        self.process = psutil.Process()
        self._monitoring = False
        self._monitor_task: Optional[asyncio.Task] = None
        self._tracemalloc_started = False
        
        # Track initial GC stats
        self._initial_gc_counts = gc.get_count()
        
        # Performance counters
        self.active_queries = 0
        self.total_completed = 0
        
        # Memory baseline
        self._baseline_memory_mb: Optional[float] = None
    
    async def start(self):
        """Start monitoring in the background."""
        if self._monitoring:
            logger.warning("Resource monitor already running")
            return
        
        self.start_time = time.time()
        self._monitoring = True
        
        # Start tracemalloc for Python memory profiling
        if self.enable_tracemalloc and not tracemalloc.is_tracing():
            tracemalloc.start()
            self._tracemalloc_started = True
            logger.info("Python memory profiling (tracemalloc) enabled")
        
        # Record baseline memory
        self._baseline_memory_mb = self.process.memory_info().rss / (1024 * 1024)
        
        self._monitor_task = asyncio.create_task(self._monitor_loop())
        logger.info(f"Resource monitoring started (interval: {self.interval}s, baseline: {self._baseline_memory_mb:.1f}MB)")
    
    async def stop(self):
        """Stop monitoring."""
        if not self._monitoring:
            return
        
        self._monitoring = False
        
        if self._monitor_task:
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass
        
        # Take final snapshot
        await self._take_snapshot()
        
        # Stop tracemalloc if we started it
        if self._tracemalloc_started and tracemalloc.is_tracing():
            # Get top memory allocations before stopping
            top_stats = tracemalloc.take_snapshot().statistics('lineno')
            logger.info("Top 5 memory allocations:")
            for idx, stat in enumerate(top_stats[:5], 1):
                logger.info(f"  {idx}. {stat}")
            
            tracemalloc.stop()
            self._tracemalloc_started = False
        
        logger.info(f"Resource monitoring stopped. Collected {len(self.snapshots)} snapshots")
    
    async def _monitor_loop(self):
        """Background monitoring loop."""
        try:
            while self._monitoring:
                await self._take_snapshot()
                await asyncio.sleep(self.interval)
        except asyncio.CancelledError:
            logger.debug("Monitor loop cancelled")
            raise
        except Exception as e:
            logger.error(f"Error in monitor loop: {e}")
    
    async def _take_snapshot(self):
        """Take a resource snapshot."""
        try:
            elapsed = time.time() - self.start_time if self.start_time else 0
            
            # System metrics
            cpu_percent = psutil.cpu_percent(interval=0.1)
            memory = psutil.virtual_memory()
            
            # Process metrics
            process_memory = self.process.memory_info().rss / (1024 * 1024)  # MB
            process_cpu = self.process.cpu_percent(interval=0.1)
            
            # Python memory metrics (if tracemalloc is enabled)
            python_memory_mb = None
            python_memory_blocks = None
            python_peak_mb = None
            
            if tracemalloc.is_tracing():
                current, peak = tracemalloc.get_traced_memory()
                python_memory_mb = current / (1024 * 1024)
                python_peak_mb = peak / (1024 * 1024)
                
                # Get memory block count
                snapshot = tracemalloc.take_snapshot()
                python_memory_blocks = len(snapshot.statistics('lineno'))
            
            # Garbage collection stats
            gc_counts = gc.get_count()
            gc_collections = {
                0: gc_counts[0] - self._initial_gc_counts[0],
                1: gc_counts[1] - self._initial_gc_counts[1],
                2: gc_counts[2] - self._initial_gc_counts[2]
            }
            gc_objects = len(gc.get_objects())
            
            snapshot = ResourceSnapshot(
                timestamp=time.time(),
                elapsed_seconds=elapsed,
                cpu_percent=cpu_percent,
                cpu_count=psutil.cpu_count(),
                memory_used_mb=memory.used / (1024 * 1024),
                memory_percent=memory.percent,
                memory_available_mb=memory.available / (1024 * 1024),
                process_memory_mb=process_memory,
                process_cpu_percent=process_cpu,
                python_memory_mb=python_memory_mb,
                python_memory_blocks=python_memory_blocks,
                python_peak_mb=python_peak_mb,
                gc_collections=gc_collections,
                gc_objects=gc_objects,
                active_queries=self.active_queries,
                total_completed=self.total_completed
            )
            
            self.snapshots.append(snapshot)
            
            # Calculate memory growth
            memory_growth = process_memory - self._baseline_memory_mb if self._baseline_memory_mb else 0
            
            logger.debug(
                f"Resource snapshot: CPU={cpu_percent:.1f}%, "
                f"Mem={memory.percent:.1f}%, "
                f"Process={process_memory:.1f}MB (+{memory_growth:.1f}MB), "
                f"Python={python_memory_mb:.1f}MB" if python_memory_mb else f"Process={process_memory:.1f}MB (+{memory_growth:.1f}MB)"
            )
        
        except Exception as e:
            logger.error(f"Error taking resource snapshot: {e}")
    
    def get_summary(self) -> Dict[str, Any]:
        """Get summary of resource usage."""
        if not self.snapshots:
            return {
                "status": "no_data",
                "message": "No resource snapshots collected"
            }
        
        # Calculate statistics
        cpu_values = [s.cpu_percent for s in self.snapshots]
        memory_values = [s.memory_percent for s in self.snapshots]
        process_memory_values = [s.process_memory_mb for s in self.snapshots]
        
        # Python memory stats (if available)
        python_memory_values = [s.python_memory_mb for s in self.snapshots if s.python_memory_mb is not None]
        gc_object_values = [s.gc_objects for s in self.snapshots]
        
        # Detect trends
        memory_trend = self._calculate_trend(process_memory_values)
        cpu_trend = self._calculate_trend(cpu_values)
        
        # Memory leak analysis
        memory_growth_mb = process_memory_values[-1] - process_memory_values[0] if len(process_memory_values) > 1 else 0
        memory_growth_rate = memory_growth_mb / (self.snapshots[-1].elapsed_seconds / 3600) if self.snapshots[-1].elapsed_seconds > 0 else 0  # MB per hour
        
        # GC analysis
        total_gc_collections = sum(self.snapshots[-1].gc_collections.values()) if self.snapshots[-1].gc_collections else 0
        avg_gc_per_hour = (total_gc_collections / (self.snapshots[-1].elapsed_seconds / 3600)) if self.snapshots[-1].elapsed_seconds > 0 else 0
        
        summary = {
            "status": "completed",
            "duration_seconds": self.snapshots[-1].elapsed_seconds,
            "snapshot_count": len(self.snapshots),
            "baseline_memory_mb": self._baseline_memory_mb,
            "cpu": {
                "min": min(cpu_values),
                "max": max(cpu_values),
                "avg": sum(cpu_values) / len(cpu_values),
                "trend": cpu_trend
            },
            "memory": {
                "min_percent": min(memory_values),
                "max_percent": max(memory_values),
                "avg_percent": sum(memory_values) / len(memory_values),
            },
            "process_memory": {
                "min_mb": min(process_memory_values),
                "max_mb": max(process_memory_values),
                "avg_mb": sum(process_memory_values) / len(process_memory_values),
                "trend": memory_trend,
                "growth_mb": memory_growth_mb,
                "growth_rate_mb_per_hour": memory_growth_rate,
                "potential_leak": memory_trend > 10 or memory_growth_rate > 50  # >10% increase or >50MB/hour
            },
            "garbage_collection": {
                "total_collections": total_gc_collections,
                "collections_per_hour": avg_gc_per_hour,
                "final_object_count": gc_object_values[-1] if gc_object_values else 0,
                "object_count_trend": self._calculate_trend(gc_object_values) if gc_object_values else 0
            },
            "snapshots": [s.to_dict() for s in self.snapshots]
        }
        
        # Add Python memory stats if available
        if python_memory_values:
            python_trend = self._calculate_trend(python_memory_values)
            python_growth = python_memory_values[-1] - python_memory_values[0]
            
            summary["python_memory"] = {
                "min_mb": min(python_memory_values),
                "max_mb": max(python_memory_values),
                "avg_mb": sum(python_memory_values) / len(python_memory_values),
                "trend": python_trend,
                "growth_mb": python_growth,
                "peak_mb": max([s.python_peak_mb for s in self.snapshots if s.python_peak_mb is not None])
            }
        
        return summary
    
    def _calculate_trend(self, values: List[float]) -> float:
        """
        Calculate trend as percentage change from start to end.
        Positive = increasing, Negative = decreasing
        """
        if len(values) < 2:
            return 0.0
        
        # Use first 3 and last 3 values for smoothing
        start_avg = sum(values[:min(3, len(values))]) / min(3, len(values))
        end_avg = sum(values[-min(3, len(values)):]) / min(3, len(values))
        
        if start_avg == 0:
            return 0.0
        
        return ((end_avg - start_avg) / start_avg) * 100
    
    def update_counters(self, active: int, completed: int):
        """Update performance counters."""
        self.active_queries = active
        self.total_completed = completed
