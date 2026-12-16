"""Configuration management for WebSearch MCP Server."""

import os
import json
import logging
from dataclasses import dataclass, field
from typing import List, Optional
import boto3

logger = logging.getLogger(__name__)


@dataclass
class AWSConfig:
    """AWS configuration."""
    region: str
    profile: Optional[str] = None


@dataclass
class GoogleSearchConfig:
    """Google Custom Search API configuration."""
    api_key: str
    search_engine_id: str
    allowed_domains: List[str]
    max_results_per_query: int = 10


@dataclass
class BedrockConfig:
    """Bedrock reranking configuration."""
    reranking_model_arn: str = "arn:aws:bedrock:us-west-2::foundation-model/cohere.rerank-v3-5:0"
    region: str = "us-west-2"


@dataclass
class ServerConfig:
    """Server configuration."""
    host: str = "0.0.0.0"
    port: int = 8080
    workers: int = 1
    log_level: str = "info"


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
    def from_env(cls, aws_region: str) -> Optional['Auth0Config']:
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


class Config:
    """Main configuration class with AWS Secrets Manager integration."""
    
    def __init__(self):
        self.aws = AWSConfig(
            region=os.getenv("AWS_REGION", "us-west-2"),
            profile=os.getenv("AWS_PROFILE")
        )
        
        # Get Google API credentials from AWS Secrets Manager
        google_api_key, google_search_engine_id = self._get_google_credentials()
        
        self.google_search = GoogleSearchConfig(
            api_key=google_api_key,
            search_engine_id=google_search_engine_id,
            allowed_domains=self._parse_allowed_domains(),
            max_results_per_query=int(os.getenv("MAX_RESULTS_PER_QUERY", "10"))
        )
        
        self.bedrock = BedrockConfig(
            reranking_model_arn=os.getenv("BEDROCK_RERANKING_MODEL_ARN", "arn:aws:bedrock:us-west-2::foundation-model/cohere.rerank-v3-5:0"),
            region=self.aws.region
        )
        
        self.server = ServerConfig(
            host=os.getenv("SERVER_HOST", "0.0.0.0"),
            port=int(os.getenv("SERVER_PORT", "8080")),
            workers=int(os.getenv("WORKERS", "1")),
            log_level=os.getenv("LOG_LEVEL", "info")
        )
        
        # Initialize Auth0 configuration
        self.auth0 = Auth0Config.from_env(self.aws.region)
        
        logger.info(f"Configuration loaded: Region={self.aws.region}, Allowed domains={self.google_search.allowed_domains}")
    
    @property
    def is_auth_enabled(self) -> bool:
        """Check if Auth0 authentication is enabled."""
        return self.auth0 is not None and self.auth0.enabled
    
    def _get_google_credentials(self) -> tuple[str, str]:
        """
        Retrieve Google API credentials from AWS Secrets Manager.
        
        Expected secret format in AWS Secrets Manager:
        {
            "GOOGLE_API_KEY": "your-api-key",
            "GOOGLE_SEARCH_ENGINE_ID": "your-search-engine-id"
        }
        
        Falls back to environment variables if secret retrieval fails.
        """
        secret_name = os.getenv("GOOGLE_CREDENTIALS_SECRET", "google_search_api_credentials")
        
        try:
            # Create a Secrets Manager client
            session = boto3.session.Session(region_name=self.aws.region)
            client = session.client(service_name='secretsmanager')
            
            logger.info(f"Retrieving Google credentials from AWS Secrets Manager: {secret_name}")
            response = client.get_secret_value(SecretId=secret_name)
            
            if 'SecretString' in response:
                secret = json.loads(response['SecretString'])
                api_key = secret.get('GOOGLE_API_KEY')
                search_engine_id = secret.get('GOOGLE_SEARCH_ENGINE_ID')
                
                if api_key and search_engine_id:
                    logger.info("Successfully retrieved Google credentials from Secrets Manager")
                    return api_key, search_engine_id
                else:
                    logger.warning("Google credentials incomplete in Secrets Manager, falling back to environment variables")
        
        except Exception as e:
            logger.warning(f"Failed to retrieve from Secrets Manager: {e}. Falling back to environment variables")
        
        # Fallback to environment variables
        api_key = os.getenv("GOOGLE_API_KEY")
        search_engine_id = os.getenv("GOOGLE_SEARCH_ENGINE_ID")
        
        if not api_key or not search_engine_id:
            raise ValueError(
                "Google API credentials not found. Please set GOOGLE_API_KEY and GOOGLE_SEARCH_ENGINE_ID "
                "in AWS Secrets Manager or as environment variables."
            )
        
        logger.info("Using Google credentials from environment variables")
        return api_key, search_engine_id
    
    def _parse_allowed_domains(self) -> List[str]:
        """Parse allowed domains from environment variable."""
        domains_str = os.getenv("ALLOWED_DOMAINS", "")
        if not domains_str:
            return []  # No domain restrictions if not configured
        domains = [d.strip() for d in domains_str.split(",") if d.strip()]
        return domains


# Global config instance
config = Config()
