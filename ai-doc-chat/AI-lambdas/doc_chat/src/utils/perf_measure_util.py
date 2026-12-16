import time
import logging
from typing import Callable, Any
import functools

from .logger_util import LoggerUtil

logger = LoggerUtil.get_logger("PerformanceMonitor", level=logging.INFO, console_output=True)


class PerformanceMonitor:
    """
    Utility class for monitoring and logging performance metrics.
    """
    
    @staticmethod
    def measure_execution_time(func_name: str = None):
        """
        Decorator to measure and log execution time of functions.
        
        Args:
            func_name: Optional custom name for the function (defaults to function.__name__)
            
        Returns:
            Callable: Decorated function
        """
        def decorator(func):
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                start_time = time.time()
                result = func(*args, **kwargs)
                elapsed_time = time.time() - start_time
                
                # Use provided name or function name
                name = func_name or func.__name__
                logger.info(f"{name} completed in {elapsed_time:.2f} seconds")
                
                return result
            return wrapper
        return decorator
    
    @staticmethod
    def execution_timer():
        """
        Context manager for timing code blocks.
        
        Usage:
            with PerformanceMonitor.execution_timer() as timer:
                # Code to measure
                
            print(f"Execution took {timer.elapsed:.2f} seconds")
        
        Returns:
            Timer context manager
        """
        class Timer:
            def __init__(self):
                self.start = None
                self.elapsed = 0
                
            def __enter__(self):
                self.start = time.time()
                return self
                
            def __exit__(self, *args):
                self.elapsed = time.time() - self.start
                
        return Timer()