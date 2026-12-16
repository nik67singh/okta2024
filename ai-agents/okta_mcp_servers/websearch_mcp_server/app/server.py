"""
WebSearch MCP Server - Main Server Entry Point

Modular architecture with Google Custom Search API and Bedrock reranking.

Performance improvements:
- TRUE async support using ThreadPoolExecutor
- Connection pooling for AWS clients
- Google API result caching (5 min TTL)
- Domain-restricted search with reranking
"""

import os
import json
import logging
import time
import signal
import sys
from typing import Any, Dict, List

import uvicorn
from fastmcp import FastMCP
from starlette.responses import Response, JSONResponse
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.requests import Request

# Import our modular components
from config import config
from services import HealthCheckService, RerankingService, _client_manager
from auth import Auth0Validator, require_auth
import tools

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ============================================================================
# STARTUP DIAGNOSTICS - Log environment configuration
# ============================================================================
logger.info("=" * 80)
logger.info("🚀 WEBSEARCH MCP SERVER STARTUP")
logger.info("=" * 80)
logger.info(f"📋 Environment Variables:")
logger.info(f"   AUTH0_ENABLED: {os.getenv('AUTH0_ENABLED', 'NOT SET')}")
logger.info(f"   AUTH0_SECRET_NAME: {os.getenv('AUTH0_SECRET_NAME', 'NOT SET')}")
logger.info(f"   AUTH0_JWKS_CACHE_DURATION: {os.getenv('AUTH0_JWKS_CACHE_DURATION', 'NOT SET')}")
logger.info(f"   AWS_REGION: {os.getenv('AWS_REGION', 'NOT SET')}")
logger.info(f"   PORT: {os.getenv('PORT', 'NOT SET')}")
logger.info(f"   WORKERS: {os.getenv('WORKERS', 'NOT SET')}")
logger.info(f"   GOOGLE_CREDENTIALS_SECRET: {os.getenv('GOOGLE_CREDENTIALS_SECRET', 'NOT SET')}")
logger.info("=" * 80)

# Initialize FastMCP server
mcp = FastMCP(
    'websearch-mcp-server',
    instructions='Web search using Google Custom Search API with optional domain restrictions, Bedrock Cohere reranking, and full webpage content extraction. Configure ALLOWED_DOMAINS environment variable for domain filtering.',
)

# Initialize Auth0 validator if enabled
auth0_validator = None
if config.is_auth_enabled:
    logger.info("=" * 80)
    logger.info("🔐 Initializing Auth0 authentication...")
    logger.info("=" * 80)
    auth0_validator = Auth0Validator(config.auth0)
    logger.info(f"✅ Auth0 validator initialized")
    logger.info(f"   Domain: {config.auth0.domain}")
    logger.info(f"   Audience: {config.auth0.audience}")
    logger.info("=" * 80)
else:
    logger.warning("=" * 80)
    logger.warning("⚠️  Auth0 authentication is DISABLED")
    logger.warning("   All endpoints are publicly accessible!")
    logger.warning("=" * 80)

# Global health state
health_state = {
    "status": "starting",
    "last_check": None,
    "startup_time": time.time(),
    "services": {
        "google_api": {"status": "unknown", "last_check": None, "error": None},
        "bedrock": {"status": "unknown", "last_check": None, "error": None}
    }
}


# ============================================================================
# REGISTER MCP TOOL
# ============================================================================

@mcp.tool(name='domain_restricted_web_search')
async def domain_restricted_web_search_tool(
    queries: List[str],
    original_query: str = None,
    max_results: int = 10,
    enable_reranking: bool = True,
    enable_web_scraping: bool = False,
    num_pages_to_scrape: int = 3
) -> Dict[str, Any]:
    """
    Search Google with optional domain restrictions, reranking, and full webpage scraping.

    This tool searches Google Custom Search API with optional domain restrictions,
    Bedrock Cohere reranking for improved relevance, and automatic full webpage
    content extraction for top results.

    Parameters:
        queries (List[str]): List of search queries to execute (required)
        original_query (str, optional): Original user query for context/reranking (will be added to queries)
        max_results (int, optional): Maximum number of results to return (default: 10, max: 10)
        enable_reranking (bool, optional): Enable Bedrock Cohere reranking (default: True)
        enable_web_scraping (bool, optional): Enable full webpage content extraction (default: False)
        num_pages_to_scrape (int, optional): Number of top results to scrape full content (default: 3, max: 5)

    Returns:
        Dict containing search results with full webpage content, performance metrics, and features used
    """
    return await tools.domain_restricted_web_search(
        queries=queries,
        original_query=original_query,
        max_results=min(max_results, 10),  # Google API limit
        enable_reranking=enable_reranking,
        enable_web_scraping=enable_web_scraping,
        num_pages_to_scrape=min(num_pages_to_scrape, 5)  # Limit to 5 for performance
    )


# ============================================================================
# HEALTH CHECK LOGIC
# ============================================================================

async def perform_health_checks():
    """Perform comprehensive health checks on all services."""
    current_time = time.time()
    
    # Check Google API
    try:
        google_health = await HealthCheckService.check_google_api()
        health_state["services"]["google_api"] = {
            "status": google_health["status"],
            "last_check": current_time,
            "error": None if google_health["status"] == "healthy" else google_health["message"]
        }
        logger.info(f"Google API health check: {google_health['status']}")
    except Exception as e:
        health_state["services"]["google_api"] = {
            "status": "unhealthy",
            "last_check": current_time,
            "error": str(e)
        }
        logger.error(f"Google API health check failed: {e}")
    
    # Check Bedrock
    try:
        bedrock_health = await HealthCheckService.check_bedrock()
        health_state["services"]["bedrock"] = {
            "status": bedrock_health["status"],
            "last_check": current_time,
            "error": None if bedrock_health["status"] == "healthy" else bedrock_health["message"]
        }
        logger.info(f"Bedrock health check: {bedrock_health['status']}")
    except Exception as e:
        health_state["services"]["bedrock"] = {
            "status": "unhealthy",
            "last_check": current_time,
            "error": str(e)
        }
        logger.error(f"Bedrock health check failed: {e}")
    
    # Update overall status
    health_state["last_check"] = current_time
    all_healthy = all(
        service["status"] == "healthy" 
        for service in health_state["services"].values()
    )
    health_state["status"] = "healthy" if all_healthy else "degraded"
    
    logger.info(f"Health check complete. Overall status: {health_state['status']}")


# ============================================================================
# CUSTOM ROUTES
# ============================================================================

@mcp.custom_route("/websearch/health", methods=["GET"])
async def health_check(request: Request):
    """Health check endpoint with detailed service status."""
    # Perform health checks
    await perform_health_checks()
    
    uptime = time.time() - health_state["startup_time"]
    
    # Get Auth0 status
    auth0_status = {
        "enabled": config.is_auth_enabled,
        "configured": config.auth0 is not None
    }
    
    if auth0_validator and config.is_auth_enabled:
        auth0_status.update({
            "domain": config.auth0.domain,
            "audience": config.auth0.audience,
            "jwks_cache": auth0_validator.get_cache_stats()
        })
    
    return Response(json.dumps({
        'status': health_state['status'],
        'uptime_seconds': int(uptime),
        'last_check': health_state['last_check'],
        'tools': {
            'server_info': {
                'name': 'websearch-mcp-server',
                'version': '2.1.0',  # Updated with Auth0
                'description': 'Domain-restricted web search with Google API and Bedrock reranking'
            },
            'services': health_state['services'],
            'authentication': auth0_status,
            'configuration': {
                'allowed_domains': config.google_search.allowed_domains,
                'reranking_model': config.bedrock.reranking_model_arn,
                'region': config.aws.region
            }
        }
    }, indent=4))


@mcp.custom_route("/health", methods=["GET"])
async def basic_health_check(request: Request):
    """
    Basic health check endpoint for Docker/ALB with Bedrock pre-warming.

    This endpoint is called every 30 seconds by Docker/ECS health checks.
    Every 210 seconds (3.5 minutes), it performs a Bedrock warmup call
    to prevent cold starts.
    """
    current_time = time.time()

    # Check if we need to perform Bedrock warmup (every 210 seconds = 3.5 minutes)
    if (health_state["last_check"] is None or
        current_time - health_state["last_check"] > 210):

        try:
            logger.info("🔥 [Health Check] Performing Bedrock warmup (210s interval)")

            # Get Bedrock client
            bedrock_client = RerankingService._get_bedrock_client()

            # Perform warmup with 3 sample documents as requested
            warmup_query = "sample warmup query to keep endpoint active"
            warmup_sources = [
                {
                    "type": "INLINE",
                    "inlineDocumentSource": {
                        "type": "JSON",
                        "jsonDocument": {
                            "text": "This is the first sample document for Bedrock Cohere endpoint warmup to prevent cold starts."
                        }
                    }
                },
                {
                    "type": "INLINE",
                    "inlineDocumentSource": {
                        "type": "JSON",
                        "jsonDocument": {
                            "text": "This is the second sample document for maintaining Bedrock model availability and reducing latency."
                        }
                    }
                },
                {
                    "type": "INLINE",
                    "inlineDocumentSource": {
                        "type": "JSON",
                        "jsonDocument": {
                            "text": "This is the third sample document ensuring the Cohere reranking model stays warm and responsive."
                        }
                    }
                }
            ]

            warmup_start = time.time()
            warmup_response = bedrock_client.rerank(
                queries=[{"type": "TEXT", "textQuery": {"text": warmup_query}}],
                sources=warmup_sources,
                rerankingConfiguration={
                    "type": "BEDROCK_RERANKING_MODEL",
                    "bedrockRerankingConfiguration": {
                        "modelConfiguration": {"modelArn": config.bedrock.reranking_model_arn},
                        "numberOfResults": 3
                    }
                }
            )
            warmup_elapsed = time.time() - warmup_start

            # Update health state
            health_state["last_check"] = current_time
            health_state["services"]["bedrock"] = {
                "status": "healthy",
                "last_check": current_time,
                "error": None,
                "warmup_time": warmup_elapsed
            }

            logger.info(f"✅ [Health Check] Bedrock warmup successful in {warmup_elapsed:.3f}s")

        except Exception as e:
            logger.error(f"❌ [Health Check] Bedrock warmup failed: {e}")
            health_state["services"]["bedrock"] = {
                "status": "unhealthy",
                "last_check": current_time,
                "error": str(e),
                "warmup_time": None
            }

    # Return basic health status with warmup info
    return Response(json.dumps({
        'status': 'healthy',
        'service': 'websearch-mcp-server',
        'timestamp': current_time,
        'last_bedrock_warmup': health_state.get("last_check"),
        'bedrock_status': health_state["services"]["bedrock"].get("status", "unknown")
    }))


@mcp.custom_route("/websearch/tools/inspect", methods=["GET"])
async def tools_inspect(request: Request):
    """Endpoint to inspect available tools (protected)."""
    # Apply auth protection if enabled
    if auth0_validator and config.is_auth_enabled:
        auth_check = require_auth(auth0_validator, required_scope='read:websearch')
        protected_handler = auth_check(tools_inspect_handler)
        return await protected_handler(request)
    else:
        return await tools_inspect_handler(request)


async def tools_inspect_handler(request: Request):
    """Handler for tools inspection."""
    tools_info = []
    try:
        # Try list_tools() first (newer FastMCP versions)
        tool_list = await mcp._tool_manager.list_tools()
    except AttributeError:
        # Fall back to get_tools() for older FastMCP versions
        tool_list = await mcp._tool_manager.get_tools()
    
    for tool in tool_list:
        tools_info.append({
            'name': tool.name,
            'description': tool.description,
            'parameters': tool.parameters
        })
    return Response(json.dumps({'tools': tools_info}, indent=4))


# ============================================================================
# SERVER SETUP
# ============================================================================

# Create ASGI app
app = mcp.http_app(path="/websearch/mcp", stateless_http=True)

# Add authentication middleware if enabled
if auth0_validator and config.is_auth_enabled:
    logger.info("🔐 Adding Auth0 authentication middleware to /websearch/mcp endpoint")
    
    @app.middleware("http")
    async def auth_middleware(request: Request, call_next):
        """
        Authentication middleware for MCP endpoint.
        
        Public endpoints (no auth):
        - /health
        - /websearch/health
        
        Protected endpoints (require auth):
        - /websearch/mcp (requires 'read:websearch' scope)
        - /websearch/tools/inspect (requires 'read:websearch' scope)
        """
        # List of public endpoints (no authentication required)
        public_paths = ['/health', '/websearch/health']
        
        if request.url.path in public_paths:
            # Allow public access
            return await call_next(request)
        
        # For protected endpoints, require authentication
        if request.url.path in ['/websearch/mcp', '/websearch/tools/inspect']:
            # Extract token
            from auth import extract_token
            auth_header = request.headers.get('Authorization')
            token = extract_token(auth_header)
            
            if not token:
                logger.warning(f"❌ No token provided for {request.url.path}")
                return JSONResponse(
                    content={
                        "error": "unauthorized",
                        "message": "No authorization token provided. Please include 'Authorization: Bearer <token>' header."
                    },
                    status_code=401
                )
            
            # Validate token
            try:
                from jose import JWTError
                payload = auth0_validator.validate_token(token)
                
                # Check required scope
                required_scope = 'read:websearch'
                if not auth0_validator.check_scope(payload, required_scope):
                    logger.warning(f"❌ Insufficient scope for {request.url.path}")
                    return JSONResponse(
                        content={
                            "error": "forbidden",
                            "message": f"Insufficient permissions. Required scope: {required_scope}"
                        },
                        status_code=403
                    )
                
                # Store payload in request state
                request.state.token_payload = payload
                logger.info(f"✅ Authenticated request for {request.url.path} from {payload.get('sub')}")
                
            except JWTError as e:
                logger.error(f"❌ Token validation failed for {request.url.path}: {e}")
                return JSONResponse(
                    content={
                        "error": "unauthorized",
                        "message": str(e)
                    },
                    status_code=401
                )
        
        # Continue to next middleware/handler
        return await call_next(request)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add Gzip middleware
app.add_middleware(GZipMiddleware, minimum_size=1000)


# ============================================================================
# STARTUP & SHUTDOWN
# ============================================================================

@app.on_event("startup")
async def startup_event():
    """
    Server startup event with AWS client pre-warming.
    
    Pre-warming AWS clients on server startup prevents cold starts on first request.
    
    Note: @app.on_event is deprecated in Starlette but still functional.
    FastMCP's http_app() may not support lifespan parameter yet.
    """
    logger.info("=" * 80)
    logger.info("🚀 Starting WebSearch MCP Server v2.0.0 (Refactored)")
    logger.info("=" * 80)
    logger.info(f"Configuration: Region={config.aws.region}, Workers={config.server.workers}")
    logger.info(f"Allowed domains: {config.google_search.allowed_domains}")
    logger.info(f"Performance: TRUE async support with ThreadPoolExecutor")
    logger.info("=" * 80)
    
    try:
        # Pre-warm Bedrock client for reranking (prevents cold starts!)
        logger.info("Pre-warming Bedrock client for reranking...")
        start_time = time.time()
        RerankingService._get_bedrock_client()
        elapsed = time.time() - start_time
        logger.info(f"✅ Bedrock client initialized in {elapsed:.3f}s")
        
    except Exception as e:
        logger.error(f"❌ Error during Bedrock pre-warming: {e}")
        logger.error("Server will continue, but reranking may be slower on first request")
    
    logger.info("=" * 80)
    
    # Perform initial health check
    await perform_health_checks()
    
    logger.info("=" * 80)
    logger.info("🎉 WebSearch MCP Server started successfully!")
    logger.info("=" * 80)


@app.on_event("shutdown")
async def shutdown_event():
    """Server shutdown event."""
    logger.info("Shutting down WebSearch MCP Server...")


# ============================================================================
# SIGNAL HANDLERS
# ============================================================================

def signal_handler(sig, frame):
    """Handle shutdown signals gracefully."""
    logger.info(f"Received signal {sig}, shutting down...")
    sys.exit(0)


# ============================================================================
# MAIN
# ============================================================================

if __name__ == '__main__':
    # Set startup time for uptime calculation
    health_state["startup_time"] = time.time()
    
    # Register signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    logger.info(f"Starting WebSearch MCP Server v2.0.0 (Refactored)")
    logger.info(f"Configuration: Region={config.aws.region}, Workers={config.server.workers}")
    logger.info(f"Performance: TRUE async support with ThreadPoolExecutor")
    
    # PRE-WARM AWS CLIENTS BEFORE UVICORN STARTS
    # This guarantees execution even if @app.on_event doesn't fire
    logger.info("=" * 80)
    logger.info("🚀 PRE-WARMING AWS CLIENTS (before uvicorn)...")
    logger.info("=" * 80)
    
    try:
        logger.info("Initializing Bedrock client for reranking...")
        start_time = time.time()
        RerankingService._get_bedrock_client()
        elapsed = time.time() - start_time
        logger.info(f"✅ Bedrock client initialized in {elapsed:.3f}s")
        
        logger.info("=" * 80)
        logger.info("🎉 Bedrock client pre-warmed successfully!")
        logger.info("=" * 80)
        
    except Exception as e:
        logger.error(f"❌ Error during Bedrock pre-warming: {e}")
        logger.error("Server will continue, but reranking may be slower on first request")
    
    # Run server with string import for proper worker initialization
    uvicorn.run(
        "server:app",  # Use string import for multiprocessing
        host=config.server.host,
        port=config.server.port,
        workers=config.server.workers,
        log_level=config.server.log_level,
        access_log=True,
        reload=False  # Disable in production
    )
