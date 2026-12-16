# TDI Test Automation Portal — spike image (DPE-688)
#
# Single-container, single-port: `reflex run --env prod` compiles the static
# frontend and serves it together with the backend (event websocket, /ping,
# /_upload, /_health) on port 3000. That is what makes this fit the one-container
# ECS Fargate task shape copied from the Locust module.
#
# Build (inside the Okta network — see the CA note below):
#   ./scripts/generate-okta-ca-bundle.sh
#   docker build -t tdi-test-automation-portal .
# Run:
#   docker run --rm -p 3000:3000 tdi-test-automation-portal
# Verify (the exact path the ALB target group probes):
#   curl localhost:3000/_health   -> {"status":true}

FROM python:3.13-slim

WORKDIR /app

# unzip + curl: reflex installs bun to build the frontend bundle.
# ca-certificates: TLS for the npm registry during that build.
# nodejs: `reflex run --env prod` recompiles the frontend on container start, and
#   bun's `react-router build` shells out to `node`. Without it the container dies
#   with "env: 'node': No such file or directory" (exit 127) before ever binding
#   port 3000 — so the ALB health check would never pass.
# NOTE: Debian slim ships Node 20, and Reflex warns it wants >= 22. Harmless for
# this spike (the build completes and the app serves), but for the real Phase 1
# image install Node 22+ from NodeSource rather than apt.
RUN apt-get update -qq \
    && apt-get install -y --no-install-recommends curl unzip ca-certificates nodejs \
    && rm -rf /var/lib/apt/lists/*

# Optional Okta TLS-inspection CA bundle. Locally, inside the Okta network,
# generate it with scripts/generate-okta-ca-bundle.sh. It is gitignored because
# it comes from the local macOS System keychain. Outside the inspecting proxy,
# including Linux CI runners, this file is normally absent and the stock trust
# store is sufficient.
COPY okta-ca-bundle.cr[t] /usr/local/share/ca-certificates/
RUN if [ -s /usr/local/share/ca-certificates/okta-ca-bundle.crt ]; then \
      update-ca-certificates \
      && echo "Trusted Okta CA bundle ($(grep -c 'BEGIN CERTIFICATE' /usr/local/share/ca-certificates/okta-ca-bundle.crt) certs)"; \
    else \
      echo "No Okta CA bundle supplied; using the image's default trust store"; \
    fi

ENV REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt \
    NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt

# Install Python dependencies. Reflex itself is public on PyPI, so no secret is
# needed for today's requirements.txt. If private packages are added, supply an
# authenticated Artifactory virtual-index URL as a BuildKit secret — never put
# credentials in ARG, ENV, a copied file, or an image layer. BuildKit exposes
# the secret file only to this RUN. The `python` virtual repo should proxy public
# PyPI too, so select it as the index (not as an extra index, which can introduce
# dependency-confusion ambiguity). URL-generation pattern via JFrog OIDC:
# tdi-regression-tests-ai-agents/.github/workflows/build-and-publish-image.yml.
#
# Local, current public-only requirements: docker build .
# Private dependency build: docker build --secret id=jfrog_pip_index,src=/path/to/index-url .
COPY requirements.txt .
RUN --mount=type=secret,id=jfrog_pip_index,required=false \
    set -eu; \
    if [ -s /run/secrets/jfrog_pip_index ]; then \
      INDEX_URL="$(cat /run/secrets/jfrog_pip_index)"; \
      PIP_INDEX_URL="$INDEX_URL" pip install --no-cache-dir -r requirements.txt; \
    else \
      echo "No private index secret supplied; installing public dependencies from PyPI"; \
      PIP_INDEX_URL=https://pypi.org/simple pip install --no-cache-dir -r requirements.txt; \
    fi

# No Chromium here: Accessibility scans run on the axe runners
# (Dockerfile.axe-runner, their own ECS service), never in the portal's task.

COPY rxconfig.py ./
COPY tdi_portal/ ./tdi_portal/
COPY assets/ ./assets/

# Compile the frontend at build time rather than on container start, so a broken
# build fails the image build instead of failing the ALB health check later.
RUN reflex export --frontend-only --no-zip

EXPOSE 3000

# One server process per container, so the in-memory report cache in
# tdi_portal/s3_reports.py is shared by every user. Reflex otherwise starts
# (CPUs x 2 + 1) workers as soon as Redis is configured, each with its own
# cache and its own cold S3 fetch. Scale with more tasks, not more workers.
ENV GRANIAN_WORKERS=1

# Non-root. Done after the build because `reflex export` writes into /app/.web.
RUN useradd --create-home --shell /usr/sbin/nologin portal \
    && chown -R portal:portal /app
USER portal

CMD ["reflex", "run", "--env", "prod"]
