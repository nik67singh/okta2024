# =============================================================================
# Okta One Regression Tests — Docker Image
# =============================================================================
# Build:  docker build -t tdi-regression-tests-ai-agents .
#
# Run the ArgoCD gate (default — no args needed, this is how the post-sync hook
# invokes it; exits non-zero if tests fail so a promotion can gate on it):
#   docker run --rm \
#     -e TEST_ENV=uat \
#     -v $(pwd)/reports:/app/reports \
#     -v ~/.aws:/root/.aws:ro \
#     tdi-regression-tests-ai-agents
#
# Run an arbitrary pytest selection instead (ad-hoc/debugging):
#   docker run --rm ... tdi-regression-tests-ai-agents \
#     bot_tests/okta_one/smoke/ -v -s --html=reports/report.html --self-contained-html
#
# Override the default script without rebuilding:
#   docker run --rm -e RUN_SCRIPT=bot_tests/okta_one/my_other_runner.py ... <image>
# =============================================================================

FROM python:3.13-slim

WORKDIR /app

# Install Python dependencies first (cached layer). tdi-ai-testing resolves from
# the internal JFrog PyPI index; everything else from public PyPI. The build has
# no ambient JFrog auth, so the authenticated index URL (token embedded) is
# supplied as a BuildKit secret and read via PIP_EXTRA_INDEX_URL for THIS RUN
# only — the secret is mounted, never copied into a layer, so the token does not
# ship in the image. Requires BuildKit (default with `docker buildx build`).
#
# Local build without the secret? Provide the index yourself, e.g.:
#   jf pipc --repo-resolve=python && jf pip install -r requirements.txt   (outside Docker)
#   — or —  export it and pass a secret:  --secret id=jfrog_pip_index,src=<file>
COPY requirements.txt .
RUN --mount=type=secret,id=jfrog_pip_index \
    PIP_EXTRA_INDEX_URL="$( [ -f /run/secrets/jfrog_pip_index ] && cat /run/secrets/jfrog_pip_index )" \
    pip install --no-cache-dir -r requirements.txt

# okta_one is Playwright-heavy (UI + ServiceNow + P0 smoke) — install the
# Chromium browser and its OS deps into the image.
RUN playwright install chromium --with-deps

# Which bot_tests suite this image targets (okta_one, external_cs, …). Set by
# the build workflow's --build-arg so the entrypoint runs the right suite's
# default script when invoked with no args. Baked in as an ENV; still overridable
# at runtime with -e BOT_SUITE=... or -e RUN_SCRIPT=...
ARG BOT_SUITE=okta_one
ENV BOT_SUITE=${BOT_SUITE}

# Default ENV vars (can be overridden at runtime or via config/.env).
# SECRET_NAME_LOCATOR is intentionally left unset: run_argo_pipeline_tests.py
# derives Okta_One_{ENV}_Credentials from TEST_ENV unless a caller sets it.
#
# AWS_PROFILE is deliberately NOT baked in. In ArgoCD the pod has no ~/.aws, so
# credentials come from the default chain (IRSA: AWS_ROLE_ARN +
# AWS_WEB_IDENTITY_TOKEN_FILE). A baked-in AWS_PROFILE is inherited by every
# process in the container — including ArgoCD's post-sync hook script — and makes
# botocore raise ProfileNotFound on the first boto3 client call, before any test
# runs. Local runs pass it explicitly: scripts/docker/run_test_docker.sh sends
# -e AWS_PROFILE=... alongside the read-only ~/.aws mount.
ENV PYTHONPATH=/app
ENV TEST_RUN_COMMENT="Running AI test in Docker"
ENV CLOUDFRONT_SECRET_NAME=Cloudfront_S3_Distribution_E7RMKLJ97G4VO_tdi-ai-regression-tests
ENV DB_SECRET_NAME=Test_Database_Credentials_Template
ENV S3_REPORT_BUCKET=tdi-ai-regression-tests
ENV TEST_REPORT_NAME=Demo_Sample_Test_In_Docker
ENV SLACK_WEBHOOK_KEY=WEBHOOK_tdi_devprod_cicd_alert
ENV SLACK_SECRET_ARN=arn:aws:secretsmanager:us-west-2:020125249763:secret:SlackConnections-WBnGM3
ENV TEST_ENV=DEV
ENV AWS_REGION=us-west-2

# Copy project source
COPY . .

# reports/ is expected to be volume-mounted so test output is accessible on host
VOLUME ["/app/reports"]

# Flexible entrypoint: .py arg -> python, no arg -> ArgoCD gate, else -> pytest
COPY scripts/docker/docker-entrypoint.sh /app/docker-entrypoint.sh
RUN chmod +x /app/docker-entrypoint.sh
ENTRYPOINT ["/app/docker-entrypoint.sh"]
