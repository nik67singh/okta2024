FROM public.ecr.aws/docker/library/python:3.12-alpine

# Set working directory
WORKDIR /app

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    VERIFY_SSL=true

# Install system dependencies
RUN apk update && \
    apk add --no-cache \
    ca-certificates \
    build-base \
    gcc \
    musl-dev \
    libffi-dev \
    openssl-dev \
    libxml2-dev \
    libxslt-dev && \
    update-ca-certificates

RUN apk add --no-cache curl    

# Copy requirements file first
COPY requirements.txt ./

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the entire application code
COPY . .

# Create non-root user
RUN addgroup -S app && \
    adduser -S app -G app -h /app && \
    chown -R app:app /app

# Switch to non-root user
USER app

# Add healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8080/health || exit 1

# Set the entrypoint to run server.py
WORKDIR /app/app
ENTRYPOINT ["python", "server.py"]
