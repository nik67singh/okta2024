import logging
from abc import ABC, abstractmethod
from typing import Dict, Any

from ..utils.logger_util import LoggerUtil



class BaseService(ABC):
    """
    Base class for all services providing common functionality.
    """
    def __init__(self):
        self.logger = LoggerUtil.get_logger('LamdaLogger', level=logging.INFO, console_output=True)
        
    @abstractmethod
    def initialize(self, config: Dict[str, Any]) -> None:
        """Initialize the service with configuration."""
        pass