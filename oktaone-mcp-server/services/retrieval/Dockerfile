# MCP server image — runs src/mcp_server/server.py on port 8080.
# Separate from Dockerfile (Streamlit) so the two services can be independently deployed.
#
# Build:
#   docker buildx build --platform linux/amd64 -f Dockerfile.mcp \
#     -t 050752611625.dkr.ecr.us-west-2.amazonaws.com/dev-rag-retrieval:latest .

FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=8080 \
    MCP_TRANSPORT=streamable-http \
    MCP_PATH_PREFIX=/udp/rag

EXPOSE 8080
EXPOSE 5688

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/udp/rag/health')" || exit 1

ENTRYPOINT ["python", "-m", "src.mcp_server.server"]
