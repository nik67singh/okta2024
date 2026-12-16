import os
import boto3
from typing import Dict, Any, Optional
from .base_service import BaseService
from ..utils.perf_measure_util import PerformanceMonitor


class ConnectionService(BaseService):
    """
    Service for managing AWS and other external connections.
    """
    def __init__(self):
        super().__init__()
        self.boto3_session = None
        
    def initialize(self, config: Dict[str, Any]) -> None:
        """
        Initialize connections based on configuration.
        
        Args:
            config: Configuration dictionary
        """
        is_local = config.get('is_local', False)
        if is_local:
            self._setup_local_connection()
            
    @PerformanceMonitor.measure_execution_time("AWS Connection Setup")
    def _setup_local_connection(self) -> None:
        """Sets up AWS connections for local development."""
        self.logger.info("Setting up AWS connection...")
        self.boto3_session = boto3.Session(
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
            aws_session_token=os.getenv("AWS_SESSION_TOKEN"),
            region_name=os.getenv("AWS_REGION_NAME")
        )
        
    def get_boto3_session(self) -> Optional[boto3.Session]:
        """
        Returns the current boto3 session.
        
        Returns:
            Optional[boto3.Session]: The boto3 session or None if not initialized
        """
        return self.boto3_session