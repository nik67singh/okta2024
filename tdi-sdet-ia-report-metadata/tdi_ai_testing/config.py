"""
Testing Configuration

Centralized configuration for all test dimensions.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class LoadTestConfig:
    """Configuration for load and performance testing."""
    
    num_queries: int = 10
    workers: int = 5
    mode: str = "concurrent"  # concurrent, sequential, rampup, sustained
    rampup_duration: int = 30  # seconds
    timeout: int = 300  # seconds per query
    
    # Sustained load testing parameters
    sustained_duration: int = 3600  # seconds (default 1 hour)
    sustained_rate: float = 1.0  # queries per second
    monitoring_interval: int = 60  # seconds between resource snapshots
    
    def validate(self):
        """Validate configuration."""
        assert self.num_queries > 0, "num_queries must be positive"
        assert self.workers > 0, "workers must be positive"
        assert self.mode in ["concurrent", "sequential", "rampup", "sustained"], \
            "mode must be concurrent, sequential, rampup, or sustained"
        assert self.timeout > 0, "timeout must be positive"
        assert self.sustained_duration > 0, "sustained_duration must be positive"
        assert self.sustained_rate > 0, "sustained_rate must be positive"
        assert self.monitoring_interval > 0, "monitoring_interval must be positive"


@dataclass
class SourceValidationConfig:
    """Configuration for source link validation testing."""
    
    num_queries: int = 10
    check_accessibility: bool = True
    verify_content: bool = True
    timeout: int = 30
    
    def validate(self):
        """Validate configuration."""
        assert self.num_queries > 0, "num_queries must be positive"
        assert self.timeout > 0, "timeout must be positive"


@dataclass
class DataMaskingConfig:
    """Configuration for data masking testing."""
    
    num_test_cases: int = 20
    pii_patterns: list = None
    test_sensitive_data: bool = True
    
    def __post_init__(self):
        if self.pii_patterns is None:
            self.pii_patterns = [
                r"\b\d{3}-\d{2}-\d{4}\b",  # SSN
                r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",  # Email
                r"\b\d{16}\b",  # Credit card
                r"\b\d{3}-\d{3}-\d{4}\b",  # Phone
            ]
    
    def validate(self):
        """Validate configuration."""
        assert self.num_test_cases > 0, "num_test_cases must be positive"


@dataclass
class AccessControlConfig:
    """Configuration for access control testing."""
    
    num_test_cases: int = 15
    test_unauthorized: bool = True
    test_cross_user: bool = True
    
    def validate(self):
        """Validate configuration."""
        assert self.num_test_cases > 0, "num_test_cases must be positive"


@dataclass
class MCPConnectivityConfig:
    """Configuration for MCP server connectivity testing."""
    
    test_kendra: bool = True
    test_websearch: bool = True
    retry_attempts: int = 3
    timeout: int = 30
    
    def validate(self):
        """Validate configuration."""
        assert self.retry_attempts > 0, "retry_attempts must be positive"
        assert self.timeout > 0, "timeout must be positive"


@dataclass
class AccuracyConfig:
    """Configuration for accuracy testing."""
    
    num_test_cases: int = 25
    reference_answers_file: Optional[str] = None
    similarity_threshold: float = 0.8
    include_hallucination_check: bool = True
    
    def validate(self):
        """Validate configuration."""
        assert self.num_test_cases > 0, "num_test_cases must be positive"
        assert 0.0 <= self.similarity_threshold <= 1.0, \
            "similarity_threshold must be between 0 and 1"


@dataclass
class TestingConfig:
    """Master configuration for all testing dimensions."""
    
    load_test: LoadTestConfig = None
    source_validation: SourceValidationConfig = None
    data_masking: DataMaskingConfig = None
    access_control: AccessControlConfig = None
    mcp_connectivity: MCPConnectivityConfig = None
    accuracy: AccuracyConfig = None
    
    # Global settings
    agent_id: str = "1"
    verbose: bool = False
    save_results: bool = True
    results_dir: str = "testing/data/results"
    
    def __post_init__(self):
        """Initialize sub-configs if not provided."""
        if self.load_test is None:
            self.load_test = LoadTestConfig()
        if self.source_validation is None:
            self.source_validation = SourceValidationConfig()
        if self.data_masking is None:
            self.data_masking = DataMaskingConfig()
        if self.access_control is None:
            self.access_control = AccessControlConfig()
        if self.mcp_connectivity is None:
            self.mcp_connectivity = MCPConnectivityConfig()
        if self.accuracy is None:
            self.accuracy = AccuracyConfig()
    
    def validate(self):
        """Validate all configurations."""
        self.load_test.validate()
        self.source_validation.validate()
        self.data_masking.validate()
        self.access_control.validate()
        self.mcp_connectivity.validate()
        self.accuracy.validate()


# Default configuration instance
DEFAULT_CONFIG = TestingConfig()
