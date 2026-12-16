"""Configuration management for Kendra MCP Server."""

import os
import json
import logging
import boto3
from typing import Optional, List
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class AWSConfig:
    """AWS configuration settings."""
    region: str
    profile: Optional[str] = None
    
    @classmethod
    def from_env(cls) -> 'AWSConfig':
        """Create AWS config from environment variables."""
        return cls(
            region=os.getenv('AWS_REGION', 'us-west-2'),
            profile=os.getenv('AWS_PROFILE')
        )


@dataclass
class KendraConfig:
    """Kendra-specific configuration."""
    
    @classmethod
    def from_env(cls) -> 'KendraConfig':
        """Create Kendra config from environment variables."""
        return cls()


@dataclass
class BedrockConfig:
    """Bedrock configuration for reranking."""
    reranking_model_arn: str
    default_max_results: int = 5
    
    @classmethod
    def from_env(cls) -> 'BedrockConfig':
        """Create Bedrock config from environment variables."""
        return cls(
            reranking_model_arn=os.getenv(
                'BEDROCK_RERANKING_MODEL_ARN',
                'arn:aws:bedrock:us-west-2::foundation-model/cohere.rerank-v3-5:0'
            ),
            default_max_results=int(os.getenv('BEDROCK_MAX_RESULTS', '5'))
        )


@dataclass
class CacheConfig:
    """Configuration for query caching."""
    enabled: bool = True  # Enable/disable query caching
    max_size: int = 100  # Maximum number of cached queries
    ttl_seconds: int = 300  # Cache TTL in seconds (5 minutes default)
    
    @classmethod
    def from_env(cls) -> 'CacheConfig':
        """Create cache config from environment variables."""
        return cls(
            enabled=os.getenv('KENDRA_CACHE_ENABLED', 'true').lower() == 'true',
            max_size=int(os.getenv('KENDRA_CACHE_MAX_SIZE', '100')),
            ttl_seconds=int(os.getenv('KENDRA_CACHE_TTL_SECONDS', '300'))
        )


@dataclass
class ExcelSearchConfig:
    """Configuration for intelligent Excel search."""
    max_rows_per_file: int = 20  # Maximum rows to return per Excel file
    context_rows: int = 2  # Extra rows around matches for context
    compact_format: bool = True  # Use compact formatting to save tokens
    enabled: bool = True  # Enable/disable Excel intelligent search
    
    @classmethod
    def from_env(cls) -> 'ExcelSearchConfig':
        """Create Excel search config from environment variables."""
        return cls(
            max_rows_per_file=int(os.getenv('EXCEL_MAX_ROWS_PER_FILE', '20')),
            context_rows=int(os.getenv('EXCEL_CONTEXT_ROWS', '2')),
            compact_format=os.getenv('EXCEL_COMPACT_FORMAT', 'true').lower() == 'true',
            enabled=os.getenv('EXCEL_INTELLIGENT_SEARCH', 'true').lower() == 'true'
        )


@dataclass
class ConcurrencyConfig:
    """Configuration for request concurrency limiting."""
    max_concurrent_rag_requests: int = 3  # Max RAG queries running simultaneously
    
    @classmethod
    def from_env(cls) -> 'ConcurrencyConfig':
        """Create concurrency config from environment variables."""
        return cls(
            max_concurrent_rag_requests=int(os.getenv('MAX_CONCURRENT_RAG_REQUESTS', '3'))
        )


@dataclass
class ServerConfig:
    """Server configuration."""
    host: str = '0.0.0.0'
    port: int = 8080
    workers: int = 1
    log_level: str = 'info'
    
    @classmethod
    def from_env(cls) -> 'ServerConfig':
        """Create server config from environment variables."""
        return cls(
            host=os.getenv('HOST', '0.0.0.0'),
            port=int(os.getenv('PORT', '8080')),
            workers=int(os.getenv('WORKERS', '1')),
            log_level=os.getenv('LOG_LEVEL', 'info')
        )


@dataclass
class Auth0Config:
    """Auth0 authentication configuration."""
    domain: str
    audience: str
    issuer: str
    algorithms: List[str] = field(default_factory=lambda: ["RS256"])
    enabled: bool = True
    jwks_cache_duration: int = 3600  # 1 hour
    
    @classmethod
    def from_env(cls) -> Optional['Auth0Config']:
        """
        Create Auth0 config from environment variables or AWS Secrets Manager.
        
        Returns None if Auth0 is not enabled.
        """
        auth0_enabled = os.getenv('AUTH0_ENABLED', 'false').lower() == 'true'
        
        if not auth0_enabled:
            logger.info("Auth0 authentication is DISABLED")
            return None
        
        logger.info("Auth0 authentication is ENABLED")
        
        # Try to load from AWS Secrets Manager first
        secret_name = os.getenv('AUTH0_SECRET_NAME', 'mcp-servers-auth0-config')
        aws_region = os.getenv('AWS_REGION', 'us-west-2')
        
        try:
            logger.info(f"Attempting to load Auth0 config from Secrets Manager: {secret_name}")
            session = boto3.session.Session()
            client = session.client(
                service_name='secretsmanager',
                region_name=aws_region
            )
            
            get_secret_value_response = client.get_secret_value(SecretId=secret_name)
            secret_string = get_secret_value_response['SecretString']
            secret_data = json.loads(secret_string)
            
            config = cls(
                domain=secret_data['AUTH0_DOMAIN'],
                audience=secret_data['AUTH0_AUDIENCE'],
                issuer=secret_data['AUTH0_ISSUER'],
                algorithms=secret_data.get('AUTH0_ALGORITHMS', ['RS256']),
                enabled=True,
                jwks_cache_duration=int(os.getenv('AUTH0_JWKS_CACHE_DURATION', '3600'))
            )
            
            logger.info(f"✅ Successfully loaded Auth0 config from Secrets Manager")
            logger.info(f"   Domain: {config.domain}")
            logger.info(f"   Audience: {config.audience}")
            
            return config
            
        except Exception as e:
            logger.warning(f"⚠️  Could not load Auth0 config from Secrets Manager: {e}")
            logger.info("Falling back to environment variables...")
            
            # Fallback to environment variables
            try:
                config = cls(
                    domain=os.getenv('AUTH0_DOMAIN'),
                    audience=os.getenv('AUTH0_AUDIENCE'),
                    issuer=os.getenv('AUTH0_ISSUER'),
                    algorithms=os.getenv('AUTH0_ALGORITHMS', 'RS256').split(','),
                    enabled=True,
                    jwks_cache_duration=int(os.getenv('AUTH0_JWKS_CACHE_DURATION', '3600'))
                )
                
                if not config.domain or not config.audience or not config.issuer:
                    raise ValueError("Missing required Auth0 configuration")
                
                logger.info(f"✅ Successfully loaded Auth0 config from environment variables")
                logger.info(f"   Domain: {config.domain}")
                logger.info(f"   Audience: {config.audience}")
                
                return config
                
            except Exception as env_error:
                logger.error(f"❌ Failed to load Auth0 config from environment: {env_error}")
                logger.error("Auth0 authentication will be DISABLED")
                return None


@dataclass
class RDSConfig:
    """RDS PostgreSQL connection configuration."""
    secret_arn: str = ""   # AWS Secrets Manager ARN (preferred)
    host: str = ""         # Direct connection fallback
    port: int = 5432
    dbname: str = ""
    user: str = ""
    password: str = ""

    @classmethod
    def from_env(cls) -> 'RDSConfig':
        return cls(
            secret_arn=os.getenv("RDS_SECRET_ARN", ""),
            host=os.getenv("RDS_HOST", ""),
            port=int(os.getenv("RDS_PORT", "5432")),
            dbname=os.getenv("RDS_DB", ""),
            user=os.getenv("RDS_USER", ""),
            password=os.getenv("RDS_PASSWORD", ""),
        )


class Config:
    """Central configuration manager."""

    def __init__(self):
        self.aws = AWSConfig.from_env()
        self.kendra = KendraConfig.from_env()
        self.bedrock = BedrockConfig.from_env()
        self.cache = CacheConfig.from_env()
        self.excel_search = ExcelSearchConfig.from_env()
        self.concurrency = ConcurrencyConfig.from_env()
        self.server = ServerConfig.from_env()
        self.auth0 = Auth0Config.from_env()
        self.rds = RDSConfig.from_env()
    
    @property
    def is_auth_enabled(self) -> bool:
        """Check if Auth0 authentication is enabled."""
        return self.auth0 is not None and self.auth0.enabled


# Global config instance
config = Config()
