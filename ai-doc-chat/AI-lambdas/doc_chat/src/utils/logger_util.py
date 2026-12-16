import os
import logging
import sys
from typing import Optional, Union


class LoggerUtil:
    """
    Centralized logging utility for consistent logging across application components.
    Provides customizable logging configuration with console and optional file output.
    """
    
    # Store logger instances to avoid duplicates
    _loggers = {}
    
    @classmethod
    def get_logger(
        cls, 
        name: str, 
        level: Union[int, str] = logging.INFO,
        console_output: bool = True,
        log_file: Optional[str] = None,
        log_format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    ) -> logging.Logger:
        """
        Get or create a logger with specified configuration.
        
        Args:
            name: Logger name, typically the module name
            level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
            console_output: Whether to log to console
            log_file: Optional file path for file logging
            log_format: Format string for log messages
            
        Returns:
            logging.Logger: Configured logger instance
        """
        # Return existing logger if already created
        if name in cls._loggers:
            return cls._loggers[name]
            
        # Create new logger
        logger = logging.getLogger(name)
        
        # Convert string level to numeric if needed
        if isinstance(level, str):
            level = getattr(logging, level.upper(), logging.INFO)
            
        logger.setLevel(level)
        
        # Prevent adding handlers if they already exist
        if not logger.handlers:
            formatter = logging.Formatter(log_format)
            
            # Add console handler
            if console_output:
                console_handler = logging.StreamHandler(sys.stdout)
                console_handler.setFormatter(formatter)
                logger.addHandler(console_handler)
                
            # Add file handler if specified
            if log_file:
                # Create directory if it doesn't exist
                log_dir = os.path.dirname(log_file)
                if log_dir and not os.path.exists(log_dir):
                    os.makedirs(log_dir)
                    
                file_handler = logging.FileHandler(log_file)
                file_handler.setFormatter(formatter)
                logger.addHandler(file_handler)
        
        # Store logger for future use
        cls._loggers[name] = logger
        return logger
    
    @classmethod
    def set_level(cls, level: Union[int, str]) -> None:
        """
        Set logging level for all existing loggers.
        
        Args:
            level: Logging level to set
        """
        if isinstance(level, str):
            level = getattr(logging, level.upper(), logging.INFO)
            
        for logger in cls._loggers.values():
            logger.setLevel(level)
    
    @staticmethod
    def configure_root_logger(
        level: Union[int, str] = logging.INFO,
        console_output: bool = True,
        log_file: Optional[str] = None,
        log_format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    ) -> None:
        """
        Configure the root logger for the entire application.
        
        Args:
            level: Logging level
            console_output: Whether to log to console
            log_file: Optional file path for file logging
            log_format: Format string for log messages
        """
        # Convert string level to numeric if needed
        if isinstance(level, str):
            level = getattr(logging, level.upper(), logging.INFO)
        
        # Configure root logger
        root_logger = logging.getLogger()
        root_logger.setLevel(level)
        
        # Remove existing handlers to avoid duplicates
        for handler in root_logger.handlers[:]:
            root_logger.removeHandler(handler)
        
        formatter = logging.Formatter(log_format)
        
        # Add console handler
        if console_output:
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setFormatter(formatter)
            root_logger.addHandler(console_handler)
            
        # Add file handler if specified
        if log_file:
            # Create directory if it doesn't exist
            log_dir = os.path.dirname(log_file)
            if log_dir and not os.path.exists(log_dir):
                os.makedirs(log_dir)
                
            file_handler = logging.FileHandler(log_file)
            file_handler.setFormatter(formatter)
            root_logger.addHandler(file_handler)