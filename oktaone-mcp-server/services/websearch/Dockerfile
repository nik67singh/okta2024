# Build stage
FROM cgr.dev/chainguard/python:latest-dev AS builder

WORKDIR /app

# Create virtual environment
RUN python -m venv /app/venv
ENV PATH="/app/venv/bin:$PATH"

# Copy requirements file first
COPY requirements.txt ./

# Install Python dependencies into venv
# Use --only-binary to force pre-built wheels (avoids SSL issues with source downloads)
RUN pip install --no-cache-dir \
    --only-binary :all: \
    --trusted-host pypi.org \
    --trusted-host files.pythonhosted.org \
    -r requirements.txt

# Production stage
FROM cgr.dev/chainguard/python:latest

WORKDIR /app

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    VERIFY_SSL=true \
    PATH="/app/venv/bin:$PATH"

# Copy virtual environment from builder
COPY --from=builder /app/venv /app/venv

# Add healthcheck (port must match SERVER_PORT=8081)
# Chainguard minimal image has no curl — use Python stdlib instead
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8081/health')" || exit 1
# Copy the entire application code
COPY . .

# Set the entrypoint to run server.py
WORKDIR /app/app
ENTRYPOINT ["python", "server.py"]
