# =============================================================================
# CI/CD DOCKERFILE FOR BUILD/TEST PHASE
# =============================================================================
FROM public.ecr.aws/docker/library/python:3.13-slim AS unified-base

WORKDIR /repo

# Single pip layer — changing any one requirements.txt only busts from here down.
# requirements-build.txt provides ruff + pytest (used for both lint and test).
COPY requirements-build.txt .
COPY common/requirements.txt  ./common/requirements.txt
COPY api/requirements.txt     ./api/requirements.txt
COPY backend/requirements.txt ./backend/requirements.txt
COPY mcp/requirements.txt     ./mcp/requirements.txt
COPY idgw/requirements.txt    ./idgw/requirements.txt

RUN pip3 install --no-cache-dir --upgrade pip \
    && pip3 install --trusted-host download.pytorch.org --trusted-host download-r2.pytorch.org --no-cache-dir --ignore-installed \
        -r requirements-build.txt \
        -r common/requirements.txt \
        -r api/requirements.txt \
        -r backend/requirements.txt \
        -r mcp/requirements.txt \
        -r idgw/requirements.txt

COPY ruff.toml .
COPY common/  ./common/
COPY api/     ./api/
COPY backend/ ./backend/
COPY idgw/   ./idgw/
COPY mcp/    ./mcp/

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/repo/common/src:/repo/api/src:/repo/backend/src:/repo/idgw/src:/repo/mcp/src

# --- lint ---
RUN ruff check common/src common/tests \
               api/src api/tests \
               backend/src backend/tests \
               idgw/src idgw/tests \
               mcp/src mcp/tests \
         --config ruff.toml

# --- test ---
RUN pytest common/tests api/tests backend/tests mcp/tests idgw/tests -v