# AI Agents - MCP Server Development Guide

A comprehensive guide for developing and deploying Model Context Protocol (MCP) servers for various integrations including Amazon Kendra and Web Search.

## Table of Contents

- [Overview](#overview)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Getting Started](#getting-started)
- [Creating a New MCP Server](#creating-a-new-mcp-server)
- [Development Workflow](#development-workflow)
- [Deployment](#deployment)
- [Testing](#testing)
- [Best Practices](#best-practices)
- [Troubleshooting](#troubleshooting)

## Overview

This repository contains MCP server implementations that extend AI assistants with additional capabilities through the Model Context Protocol. Each MCP server is containerized and can be deployed independently.

### Available MCP Servers

- **Kendra MCP Server**: Integration with Amazon Kendra for RAG (Retrieval-Augmented Generation)
- **WebSearch MCP Server**: Web search capabilities for AI assistants

## Project Structure

```
ai-agents/
├── README.md                          # This file
├── okta_mcp_servers/                  # Root directory for all MCP servers
│   ├── kendra-mcp/                    # Amazon Kendra MCP server
│   │   ├── .dockerignore
│   │   ├── deploy.env                 # Deployment environment variables
│   │   ├── Dockerfile                 # Container definition
│   │   ├── env.list                   # Environment variables list
│   │   ├── requirements.txt           # Python dependencies
│   │   └── app/                       # Application code
│   │       ├── config.py              # Configuration management
│   │       ├── server.py              # MCP server implementation
│   │       ├── services.py            # Business logic and AWS integration
│   │       ├── tools.py               # MCP tool definitions
│   │       └── utils.py               # Utility functions
│   │
│   └── websearch_mcp_server/          # Web Search MCP server
│       ├── __init__.py
│       ├── deploy.env
│       ├── Dockerfile
│       ├── env.list
│       ├── README.md
│       ├── requirements.txt
│       └── app/                       # Application code
│           ├── __init__.py
│           ├── config.py
│           ├── server.py
│           ├── services.py
│           ├── tools.py
│           └── utils.py
```

## Prerequisites

### Required Software

1. **Python 3.10+**
   ```bash
   # Install using uv (recommended)
   uv python install 3.10
   
   # Or using pyenv
   pyenv install 3.10
   ```

2. **UV Package Manager**
   ```bash
   # macOS/Linux
   curl -LsSf https://astral.sh/uv/install.sh | sh
   
   # Windows
   powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

3. **Docker** (for containerized deployment)
   ```bash
   # Verify installation
   docker --version
   docker-compose --version
   ```

4. **AWS CLI** (for Kendra MCP server)
   ```bash
   # Install AWS CLI
   pip install awscli
   
   # Configure credentials
   aws configure
   ```

### AWS Setup (for Kendra MCP Server)

1. Create an AWS account or use an existing one
2. Set up IAM user with appropriate permissions:
   - `kendra:Query`
   - `kendra:ListIndices`
   - Or attach `AmazonKendraFullAccess` managed policy
3. Create a Kendra Index with your documentation
4. Configure AWS credentials locally

## Getting Started

### Clone the Repository

```bash
git clone <repository-url>
cd ai-agents
```

### Set Up Development Environment

```bash
# Create virtual environment
uv venv

# Activate virtual environment
# On macOS/Linux:
source .venv/bin/activate

# On Windows:
.venv\Scripts\activate
```

## Creating a New MCP Server

Follow these steps to create a new MCP server:

### Step 1: Create Directory Structure

```bash
# Navigate to the MCP servers root
cd okta_mcp_servers

# Create new server directory
mkdir my-new-mcp-server
cd my-new-mcp-server

# Create required directories and files
mkdir app
touch Dockerfile requirements.txt deploy.env env.list README.md
touch app/__init__.py app/config.py app/server.py app/services.py app/tools.py app/utils.py
```

### Step 2: Define Dependencies

Create `requirements.txt`:

```txt
# Core MCP dependencies
fastmcp>=0.1.0
pydantic>=2.0.0
python-dotenv>=1.0.0

# Add your specific dependencies here
# For AWS services:
# boto3>=1.26.0
# botocore>=1.29.0

# For HTTP requests:
# httpx>=0.24.0
# requests>=2.31.0

# For async operations:
# asyncio>=3.11.0
```

### Step 3: Configure Environment Variables

Create `env.list`:

```bash
# Core configuration
FASTMCP_LOG_LEVEL=ERROR
SERVICE_NAME=my-new-mcp-server

# Add your service-specific environment variables
# Example for AWS:
# AWS_REGION=us-east-1
# AWS_PROFILE=default

# Example for API keys:
# API_KEY=your-api-key
# API_URL=https://api.example.com
```

Create `deploy.env` (for deployment):

```bash
# Deployment-specific variables
ENVIRONMENT=production
LOG_LEVEL=INFO

# Service configuration
PORT=8000
HOST=0.0.0.0
```

### Step 4: Implement Configuration Management

Create `app/config.py`:

```python
"""Configuration management for MCP server."""
import os
from typing import Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings."""
    
    # Core settings
    service_name: str = "my-new-mcp-server"
    log_level: str = "ERROR"
    
    # Add your service-specific settings
    # Example:
    # api_key: Optional[str] = None
    # api_url: str = "https://api.example.com"
    
    class Config:
        env_file = ".env"
        case_sensitive = False


def get_settings() -> Settings:
    """Get application settings."""
    return Settings()
```

### Step 5: Implement Tools

Create `app/tools.py`:

```python
"""MCP tool definitions."""
from typing import Any, Dict
from fastmcp import Tool


def create_example_tool() -> Tool:
    """Create an example MCP tool.
    
    Returns:
        Tool: A configured MCP tool
    """
    
    async def execute_example(
        query: str,
        option: str = "default"
    ) -> Dict[str, Any]:
        """Execute the example tool.
        
        Args:
            query: The query to process
            option: Optional parameter
            
        Returns:
            Dict containing the results
        """
        # Implement your tool logic here
        return {
            "status": "success",
            "query": query,
            "option": option,
            "results": []
        }
    
    return Tool(
        name="example_tool",
        description="An example MCP tool",
        function=execute_example,
        parameters={
            "query": {"type": "string", "description": "The query to process"},
            "option": {"type": "string", "description": "Optional parameter", "default": "default"}
        }
    )
```

### Step 6: Implement Services

Create `app/services.py`:

```python
"""Business logic and external service integration."""
from typing import Any, Dict, List, Optional
import logging

logger = logging.getLogger(__name__)


class ServiceClient:
    """Client for external service integration."""
    
    def __init__(self, config: Dict[str, Any]):
        """Initialize the service client.
        
        Args:
            config: Configuration dictionary
        """
        self.config = config
        # Initialize your service client here
    
    async def query(self, query: str, **kwargs) -> Dict[str, Any]:
        """Query the external service.
        
        Args:
            query: The query to execute
            **kwargs: Additional parameters
            
        Returns:
            Dict containing query results
        """
        try:
            # Implement your query logic here
            logger.info(f"Executing query: {query}")
            
            results = {
                "status": "success",
                "data": []
            }
            
            return results
            
        except Exception as e:
            logger.error(f"Query failed: {str(e)}")
            raise
    
    async def list_resources(self, **kwargs) -> List[Dict[str, Any]]:
        """List available resources.
        
        Args:
            **kwargs: Additional parameters
            
        Returns:
            List of resources
        """
        try:
            # Implement your list logic here
            logger.info("Listing resources")
            
            resources = []
            
            return resources
            
        except Exception as e:
            logger.error(f"List failed: {str(e)}")
            raise
```

### Step 7: Implement Utilities

Create `app/utils.py`:

```python
"""Utility functions."""
import logging
from typing import Any, Dict


def setup_logging(log_level: str = "ERROR") -> None:
    """Set up logging configuration.
    
    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    """
    logging.basicConfig(
        level=getattr(logging, log_level.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )


def validate_parameters(params: Dict[str, Any], required: list) -> bool:
    """Validate required parameters.
    
    Args:
        params: Parameters dictionary
        required: List of required parameter names
        
    Returns:
        True if all required parameters are present
        
    Raises:
        ValueError: If required parameters are missing
    """
    missing = [key for key in required if key not in params]
    
    if missing:
        raise ValueError(f"Missing required parameters: {', '.join(missing)}")
    
    return True


def format_response(data: Any, status: str = "success") -> Dict[str, Any]:
    """Format a standard response.
    
    Args:
        data: The response data
        status: Response status
        
    Returns:
        Formatted response dictionary
    """
    return {
        "status": status,
        "data": data
    }
```

### Step 8: Implement Server

Create `app/server.py`:

```python
"""MCP server implementation."""
import logging
from fastmcp import FastMCP
from .config import get_settings
from .tools import create_example_tool
from .services import ServiceClient
from .utils import setup_logging

# Initialize settings
settings = get_settings()
setup_logging(settings.log_level)

logger = logging.getLogger(__name__)

# Initialize MCP server
mcp = FastMCP(settings.service_name)

# Initialize service client
service_client = ServiceClient(settings.dict())

# Register tools
example_tool = create_example_tool()
mcp.add_tool(example_tool)


@mcp.resource("status")
async def get_status() -> dict:
    """Get server status.
    
    Returns:
        Server status information
    """
    return {
        "service": settings.service_name,
        "status": "running",
        "version": "1.0.0"
    }


def main():
    """Run the MCP server."""
    logger.info(f"Starting {settings.service_name}")
    mcp.run()


if __name__ == "__main__":
    main()
```

### Step 9: Create Dockerfile

Create `Dockerfile`:

```dockerfile
FROM python:3.10-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ ./app/

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV FASTMCP_LOG_LEVEL=ERROR

# Run the server
CMD ["python", "-m", "app.server"]
```

Create `.dockerignore`:

```
__pycache__/
*.pyc
*.pyo
*.pyd
.Python
env/
venv/
.venv/
*.env
.git/
.gitignore
*.md
.DS_Store
```

### Step 10: Create README

Create `README.md`:

```markdown
# My New MCP Server

Brief description of what your MCP server does.

## Features

- Feature 1
- Feature 2
- Feature 3

## Prerequisites

- Python 3.10+
- UV package manager
- [Any other specific requirements]

## Installation

### Local Installation

\`\`\`bash
# Install dependencies
uv pip install -r requirements.txt

# Set up environment variables
cp env.list .env
# Edit .env with your configuration

# Run the server
python -m app.server
\`\`\`

### Docker Installation

\`\`\`bash
# Build the image
docker build -t my-new-mcp-server .

# Run the container
docker run --env-file env.list my-new-mcp-server
\`\`\`

## Configuration

### MCP Client Configuration

Add to your MCP client configuration file:

\`\`\`json
{
  "mcpServers": {
    "my-new-mcp-server": {
      "command": "uvx",
      "args": ["my-new-mcp-server"],
      "env": {
        "FASTMCP_LOG_LEVEL": "ERROR",
        "SERVICE_NAME": "my-new-mcp-server"
      },
      "disabled": false,
      "autoApprove": []
    }
  }
}
\`\`\`

## Tools

### ExampleTool

Description of what the tool does.

- **Parameters:**
  - `query` (required): The query to process
  - `option` (optional): Optional parameter

- **Example:**
  \`\`\`
  Use the ExampleTool to process this query...
  \`\`\`

## Development

\`\`\`bash
# Install development dependencies
uv pip install -r requirements-dev.txt

# Run tests
pytest

# Run linter
ruff check .

# Format code
black .
\`\`\`

## Troubleshooting

Common issues and solutions.

## License

[Your license]
```

## Development Workflow

### Local Development

```bash
# 1. Navigate to your MCP server directory
cd okta_mcp_servers/my-new-mcp-server

# 2. Create and activate virtual environment
uv venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# 3. Install dependencies
uv pip install -r requirements.txt

# 4. Set up environment variables
cp env.list .env
# Edit .env with your configuration

# 5. Run the server
python -m app.server
```

### Testing During Development

```bash
# Install test dependencies
uv pip install pytest pytest-asyncio pytest-cov

# Run tests
pytest

# Run with coverage
pytest --cov=app tests/

# Run specific test
pytest tests/test_tools.py::test_example_tool
```

### Code Quality

```bash
# Install linting tools
uv pip install ruff black mypy

# Run linter
ruff check app/

# Format code
black app/

# Type checking
mypy app/
```

## Deployment

### Docker Deployment

```bash
# 1. Build the Docker image
cd okta_mcp_servers/my-new-mcp-server
docker build -t my-new-mcp-server:latest .

# 2. Run the container
docker run --env-file deploy.env my-new-mcp-server:latest

# 3. Run with volume mounting (for development)
docker run \
  --env-file deploy.env \
  -v $(pwd)/app:/app/app \
  my-new-mcp-server:latest
```

### Docker Compose Deployment

Create `docker-compose.yml`:

```yaml
version: '3.8'

services:
  mcp-server:
    build: .
    env_file:
      - deploy.env
    restart: unless-stopped
    networks:
      - mcp-network

networks:
  mcp-network:
    driver: bridge
```

Deploy:

```bash
# Start services
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

### Publishing to Registry

```bash
# Tag the image
docker tag my-new-mcp-server:latest registry.example.com/my-new-mcp-server:latest

# Push to registry
docker push registry.example.com/my-new-mcp-server:latest
```

## Testing

### Unit Tests

Create `tests/test_tools.py`:

```python
"""Tests for MCP tools."""
import pytest
from app.tools import create_example_tool


@pytest.mark.asyncio
async def test_example_tool():
    """Test the example tool."""
    tool = create_example_tool()
    
    result = await tool.function(query="test query")
    
    assert result["status"] == "success"
    assert result["query"] == "test query"
```

### Integration Tests

Create `tests/test_integration.py`:

```python
"""Integration tests."""
import pytest
from app.server import mcp
from app.services import ServiceClient


@pytest.mark.asyncio
async def test_end_to_end_flow():
    """Test complete workflow."""
    # Test tool execution
    tools = mcp.get_tools()
    assert len(tools) > 0
    
    # Test service integration
    client = ServiceClient({})
    result = await client.query("test")
    assert result is not None
```


## Best Practices

### Code Organization

1. **Separation of Concerns**: Keep tools, services, and utilities separate
2. **Configuration Management**: Use environment variables for all configuration
3. **Error Handling**: Implement comprehensive error handling and logging
4. **Type Hints**: Use type hints for better code documentation and IDE support

### Security

1. **Secrets Management**: Never commit secrets to version control
2. **Input Validation**: Validate all user inputs
3. **Least Privilege**: Request only necessary permissions
4. **Dependency Updates**: Regularly update dependencies for security patches

### Performance

1. **Async Operations**: Use async/await for I/O operations
2. **Connection Pooling**: Reuse connections to external services
3. **Caching**: Implement caching where appropriate
4. **Resource Limits**: Set appropriate timeouts and rate limits

### Documentation

1. **Code Comments**: Document complex logic
2. **Docstrings**: Include docstrings for all public functions
3. **README**: Maintain comprehensive README files
4. **Examples**: Provide usage examples

## Troubleshooting

### Common Issues

#### Server Won't Start

```bash
# Check Python version
python --version

# Verify dependencies
uv pip list

# Check environment variables
cat .env

# View logs
python -m app.server --log-level DEBUG
```

#### Connection Issues

```bash
# Test network connectivity
ping api.example.com

# Check firewall rules
# Verify proxy settings if applicable

# Test with curl
curl -v https://api.example.com/health
```

#### Docker Issues

```bash
# Check Docker daemon
docker ps

# View container logs
docker logs <container-id>

# Inspect container
docker inspect <container-id>

# Enter container shell
docker exec -it <container-id> /bin/bash
```

### Debug Mode

Enable debug logging:

```bash
# In env.list
FASTMCP_LOG_LEVEL=DEBUG

# Or when running
FASTMCP_LOG_LEVEL=DEBUG python -m app.server
```

### Getting Help

1. Check the [MCP documentation](https://modelcontextprotocol.io)
2. Review existing MCP server implementations
3. Check application logs for error messages
4. Open an issue in the repository

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/new-feature`)
3. Make your changes
4. Commit your changes (`git commit -am 'Add new feature'`)
5. Push to the branch (`git push origin feature/new-feature`)
6. Create a Pull Request
