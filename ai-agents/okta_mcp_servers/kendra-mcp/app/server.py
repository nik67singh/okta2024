"""
Kendra MCP Server - Main Server Entry Point

This is the main server entry point. Business logic has been moved to:
- tools.py: MCP tool definitions
- services.py: Business logic (Kendra, Reranking, Storage)
- utils.py: Utility functions (Document processing, Excel handling)
- config.py: Configuration management

Performance improvements:
- TRUE async support using ThreadPoolExecutor with boto3
- Connection pooling for AWS clients
- Parallel query execution
- Async S3 retrieval for Excel files
"""

import os
import json
import logging
import time
import signal
import sys
from typing import Any, Dict

import uvicorn
from fastmcp import FastMCP
from starlette.responses import Response, JSONResponse
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.requests import Request

# Import our modular components
from config import config
from services import KendraService, RerankingService, _client_manager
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
logger.info("🚀 KENDRA MCP SERVER STARTUP")
logger.info("=" * 80)
logger.info(f"📋 Environment Variables:")
logger.info(f"   AUTH0_ENABLED: {os.getenv('AUTH0_ENABLED', 'NOT SET')}")
logger.info(f"   AUTH0_SECRET_NAME: {os.getenv('AUTH0_SECRET_NAME', 'NOT SET')}")
logger.info(f"   AUTH0_JWKS_CACHE_DURATION: {os.getenv('AUTH0_JWKS_CACHE_DURATION', 'NOT SET')}")
logger.info(f"   AWS_REGION: {os.getenv('AWS_REGION', 'NOT SET')}")
logger.info(f"   PORT: {os.getenv('PORT', 'NOT SET')}")
logger.info(f"   WORKERS: {os.getenv('WORKERS', 'NOT SET')}")
logger.info("=" * 80)

# Initialize FastMCP server
mcp = FastMCP(
    'aws-kendra-mcp-server',
    instructions='Advanced RAG pipeline for Amazon Kendra with multi-query parallel execution, Bedrock reranking, and Excel file processing. Use KendraAdvancedRAGQuery tool for all search operations.',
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
    "startup_time": time.time(),  # Initialize at module load
    "services": {
        "kendra": {"status": "unknown", "last_check": None, "error": None},
        "s3": {"status": "unknown", "last_check": None, "error": None},
        "bedrock": {"status": "unknown", "last_check": None, "error": None}
    }
}


# ============================================================================
# REGISTER MCP TOOLS - All logic is in tools.py
# ============================================================================

@mcp.tool(name='KendraAdvancedRAGQuery')
async def kendra_advanced_rag_query_tool(
    queries: list,
    indexId: str,
    original_query: str = None,
    datasource_ids: list = None,
    enable_reranking: bool = True,
    enable_excel_processing: bool = True,
    max_results: int = 5
) -> Dict[str, Any]:
    """
    Advanced RAG pipeline that replicates ai-doc-chat capabilities.

    This tool implements a comprehensive RAG pipeline with:
    - Multi-query parallel execution (queries provided by caller)
    - Kendra datasource filtering
    - Document chunk combination and deduplication
    - Advanced reranking using Bedrock models
    - Excel/CSV file detection and retrieval
    - Confidence scoring and metadata enhancement

    Parameters:
        queries (List[str]): List of search queries to execute (required)
        indexId (str): Kendra index ID (required)
        original_query (str, optional): Original user query for tracking/context. Defaults to None.
        datasource_ids (List[str], optional): List of Kendra datasource IDs to filter results. Defaults to None.
        enable_reranking (bool, optional): Enable document reranking using Bedrock. Defaults to True.
        enable_excel_processing (bool, optional): Enable Excel/CSV file detection and retrieval. Defaults to True.
        max_results (int, optional): Maximum number of results to return. Defaults to 5.

    Returns:
        Dict containing enhanced results, confidence scores, and Excel attachments
    """
    return await tools.advanced_rag_query(
        queries=queries,
        indexId=indexId,
        original_query=original_query,
        datasource_ids=datasource_ids,
        enable_reranking=enable_reranking,
        enable_excel_processing=enable_excel_processing,
        max_results=max_results
    )


# ============================================================================
# HEALTH CHECK LOGIC
# ============================================================================

async def perform_health_checks():
    """Perform comprehensive health checks on all services."""
    current_time = time.time()
    
    # Check Kendra service
    try:
        kendra_client = _client_manager.get_client('kendra')
        # Try to list indices to verify connectivity
        response = kendra_client.list_indices(MaxResults=1)
        health_state["services"]["kendra"] = {
            "status": "healthy",
            "last_check": current_time,
            "error": None
        }
        logger.info("Kendra health check passed")
    except Exception as e:
        health_state["services"]["kendra"] = {
            "status": "unhealthy",
            "last_check": current_time,
            "error": str(e)
        }
        logger.error(f"Kendra health check failed: {e}")
    
    # Check S3 service
    try:
        s3_client = _client_manager.get_client('s3')
        # Try to list buckets to verify connectivity
        s3_client.list_buckets()
        health_state["services"]["s3"] = {
            "status": "healthy",
            "last_check": current_time,
            "error": None
        }
        logger.info("S3 health check passed")
    except Exception as e:
        health_state["services"]["s3"] = {
            "status": "unhealthy",
            "last_check": current_time,
            "error": str(e)
        }
        logger.error(f"S3 health check failed: {e}")
    
    # Check Bedrock service with actual rerank call to keep endpoint warm
    try:
        bedrock_client = _client_manager.get_client('bedrock-agent-runtime')
        
        # Make an actual rerank call with 3 sample documents to keep Bedrock Cohere endpoint warm
        # This prevents cold starts by exercising the model every 3.5 minutes
        logger.info("🔥 Warming up Bedrock Cohere endpoint with 3 sample documents...")
        warmup_query = "test query for warmup"
        warmup_sources = [
            {"type": "INLINE", "inlineDocumentSource": {"type": "JSON", "jsonDocument": {"text": "sample document one"}}},
            {"type": "INLINE", "inlineDocumentSource": {"type": "JSON", "jsonDocument": {"text": "sample document two"}}},
            {"type": "INLINE", "inlineDocumentSource": {"type": "JSON", "jsonDocument": {"text": "sample document three"}}}
        ]
        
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
        
        health_state["services"]["bedrock"] = {
            "status": "healthy",
            "last_check": current_time,
            "error": None
        }
        logger.info("✅ Bedrock warmup rerank call successful with 3 documents (endpoint kept warm)")
    except Exception as e:
        health_state["services"]["bedrock"] = {
            "status": "unhealthy",
            "last_check": current_time,
            "error": str(e)
        }
        logger.error(f"❌ Bedrock warmup rerank call failed: {e}")
    
    health_state["last_check"] = current_time


# ============================================================================
# HTTP ROUTES
# ============================================================================

@mcp.custom_route("/health", methods=["GET"])
async def basic_health_check(request: Request):
    """
    Basic health check endpoint for ALB and ECS with Bedrock pre-warming.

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
            bedrock_client = _client_manager.get_client('bedrock-agent-runtime')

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

    # Return basic health status
    return JSONResponse(
        content={
            "status": "OK",
            "service": "aws-kendra-mcp-server",
            "timestamp": current_time,
            "last_bedrock_warmup": health_state.get("last_check"),
            "bedrock_status": health_state["services"]["bedrock"].get("status", "unknown")
        },
        status_code=200
    )


@mcp.custom_route("/kendra/health", methods=["GET"])
async def detailed_health_check(request: Request):
    """Comprehensive health check endpoint."""
    try:
        # Perform health checks on demand if they're stale (older than 3.5 minutes)
        # This ensures Bedrock Cohere endpoint stays warm with periodic rerank calls
        current_time = time.time()
        if (health_state["last_check"] is None or 
            current_time - health_state["last_check"] > 210):  # 3.5 minutes (210 seconds)
            await perform_health_checks()
        
        # Determine overall health status
        all_services_healthy = all(
            service["status"] == "healthy" 
            for service in health_state["services"].values()
        )
        
        overall_status = "healthy" if all_services_healthy else "degraded"
        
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
        
        # Create response
        response_data = {
            "status": overall_status,
            "service": "kendra-mcp-server",
            "timestamp": current_time,
            "uptime": current_time - (health_state.get("startup_time", current_time)),
            "version": "2.1.0",  # Updated version with Auth0
            "services": health_state["services"],
            "authentication": auth0_status,
            "environment": {
                "aws_region": config.aws.region,
                "kendra_index_id": "configured" if config.default_kendra_index else "not-set",
                "bedrock_model_arn": "configured"
            }
        }
        
        # Return appropriate HTTP status code
        status_code = 200 if overall_status == "healthy" else 503
        return Response(json.dumps({'tools': response_data}, indent=4), status_code=status_code)
        
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        content = {
                "status": "unhealthy",
                "service": "kendra-mcp-server",
                "error": str(e),
                "timestamp": time.time()
            }
        return Response(
            json.dumps(content, indent=4),
            status_code=503
        )


@mcp.custom_route("/kendra/tools/inspect", methods=["GET"])
async def tools_inspect(request: Request):
    """Endpoint to inspect available tools (protected)."""
    # Apply auth protection if enabled
    if auth0_validator and config.is_auth_enabled:
        auth_check = require_auth(auth0_validator, required_scope='read:kendra')
        protected_handler = auth_check(tools_inspect_handler)
        return await protected_handler(request)
    else:
        return await tools_inspect_handler(request)


async def tools_inspect_handler(request: Request):
    """Handler for tools inspection."""
    tools_info = []
    tool_list = await mcp._tool_manager.list_tools()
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
app = mcp.http_app(path="/kendra/mcp", stateless_http=True)

# Add authentication middleware if enabled
if auth0_validator and config.is_auth_enabled:
    logger.info("🔐 Adding Auth0 authentication middleware to /kendra/mcp endpoint")
    
    @app.middleware("http")
    async def auth_middleware(request: Request, call_next):
        """
        Authentication middleware for MCP endpoint.
        
        Public endpoints (no auth):
        - /health
        - /kendra/health
        
        Protected endpoints (require auth):
        - /kendra/mcp (requires 'read:kendra' scope)
        - /kendra/tools/inspect (requires 'read:kendra' scope)
        """
        # Get client info for logging
        client_ip = request.client.host if request.client else "unknown"
        
        # List of public endpoints (no authentication required)
        public_paths = ['/health', '/kendra/health']
        
        if request.url.path in public_paths:
            # Allow public access
            logger.debug(f"🌐 PUBLIC ACCESS: {request.method} {request.url.path} from {client_ip}")
            return await call_next(request)
        
        # For protected endpoints, require authentication
        if request.url.path in ['/kendra/mcp', '/kendra/tools/inspect']:
            logger.info(f"🔐 AUTH REQUIRED: {request.method} {request.url.path} from {client_ip}")
            
            # Extract token
            from auth import extract_token
            auth_header = request.headers.get('Authorization')
            
            # Log if no auth header at all
            if not auth_header:
                logger.error(f"❌ AUTH DENIED: No Authorization header for {request.url.path} from {client_ip}")
            
            token = extract_token(auth_header)
            
            if not token:
                logger.error(f"❌ AUTH DENIED: Invalid/missing token for {request.url.path} from {client_ip}")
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
                required_scope = 'read:kendra'
                if not auth0_validator.check_scope(payload, required_scope):
                    logger.error(
                        f"❌ AUTH DENIED: Insufficient permissions for {request.url.path} from {client_ip}. "
                        f"Subject: {payload.get('sub')}, Required: '{required_scope}', Has: {payload.get('scope', 'none')}"
                    )
                    return JSONResponse(
                        content={
                            "error": "forbidden",
                            "message": f"Insufficient permissions. Required scope: {required_scope}"
                        },
                        status_code=403
                    )
                
                # Store payload in request state
                request.state.token_payload = payload
                logger.info(f"✅ AUTH SUCCESS: {request.url.path} - Subject: {payload.get('sub')}, Scopes: {payload.get('scope', 'none')}")
                
            except JWTError as e:
                logger.error(f"❌ AUTH DENIED: Token validation failed for {request.url.path} from {client_ip}: {e}")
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
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add GZip compression middleware
app.add_middleware(GZipMiddleware, minimum_size=1000)


# ============================================================================
# STARTUP - PRE-WARM CONNECTIONS
# ============================================================================

@app.on_event("startup")
async def startup_event():
    """
    Pre-warm AWS clients on server startup to avoid cold starts.
    
    This is critical for MCP servers - we initialize expensive clients
    (like Bedrock) once at startup, not on first request.
    
    Note: @app.on_event is deprecated in Starlette but still functional.
    FastMCP's http_app() may not support lifespan parameter yet.
    """
    logger.info("=" * 80)
    logger.info("🚀 Server Startup - Pre-warming AWS clients...")
    logger.info("=" * 80)
    
    try:
        # Pre-warm Bedrock client for reranking (this was causing cold starts!)
        logger.info("Initializing Bedrock client for reranking...")
        start_time = time.time()
        RerankingService._get_bedrock_client()
        elapsed = time.time() - start_time
        logger.info(f"✅ Bedrock client initialized in {elapsed:.3f}s")
        
        # Pre-warm other clients if needed
        logger.info("Initializing Kendra client...")
        start_time = time.time()
        _client_manager.get_client('kendra')
        elapsed = time.time() - start_time
        logger.info(f"✅ Kendra client initialized in {elapsed:.3f}s")
        
        logger.info("Initializing S3 client...")
        start_time = time.time()
        _client_manager.get_client('s3')
        elapsed = time.time() - start_time
        logger.info(f"✅ S3 client initialized in {elapsed:.3f}s")
        
        logger.info("=" * 80)
        logger.info("🎉 All AWS clients pre-warmed successfully!")
        logger.info("=" * 80)
        
    except Exception as e:
        logger.error(f"❌ Error during client pre-warming: {e}")
        logger.error("Server will continue, but first requests may be slower")


# ============================================================================
# SIGNAL HANDLERS
# ============================================================================

def handle_shutdown_signal(signum, frame):
    """Handle shutdown signals gracefully."""
    logger.info(f"Received signal {signum}, shutting down gracefully...")
    sys.exit(0)


# Register signal handlers
signal.signal(signal.SIGTERM, handle_shutdown_signal)
signal.signal(signal.SIGINT, handle_shutdown_signal)


if __name__ == '__main__':
    # Set startup time for uptime calculation
    health_state["startup_time"] = time.time()
    
    logger.info(f"Starting Kendra MCP Server v2.0.0 (Refactored)")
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
        
        logger.info("Initializing Kendra client...")
        start_time = time.time()
        _client_manager.get_client('kendra')
        elapsed = time.time() - start_time
        logger.info(f"✅ Kendra client initialized in {elapsed:.3f}s")
        
        logger.info("Initializing S3 client...")
        start_time = time.time()
        _client_manager.get_client('s3')
        elapsed = time.time() - start_time
        logger.info(f"✅ S3 client initialized in {elapsed:.3f}s")
        
        logger.info("=" * 80)
        logger.info("🎉 All AWS clients pre-warmed successfully!")
        logger.info("=" * 80)
        
    except Exception as e:
        logger.error(f"❌ Error during client pre-warming: {e}")
        logger.error("Server will continue, but first requests may be slower")
    
    uvicorn.run(
        "server:app",  # Use string import for multiprocessing
        host=config.server.host,
        port=config.server.port,
        workers=config.server.workers,
        log_level=config.server.log_level,
        access_log=True,
        reload=False  # Disable in production    
    )
