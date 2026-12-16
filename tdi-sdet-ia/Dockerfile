# =============================================================================
# AI Testing Framework — Docker Image
# =============================================================================
# Build:  docker build -t tdi-sdet-ia .
#
# Run pipeline (default):
#   docker run --rm \
#     -v $(pwd)/config/.env:/app/config/.env:ro \
#     -v $(pwd)/reports:/app/reports \
#     -v ~/.aws:/root/.aws:ro \
#     tdi-sdet-ia
#
# Run a specific pipeline script:
#   docker run --rm ... tdi-sdet-ia \
#     bot_tests/external_cs_bot/openevals/run_eval_pipeline.py
#
# Run pytest (existing behaviour):
#   docker run --rm ... tdi-sdet-ia \
#     -v -s bot_tests/react_agent_v3/test_expense_bot.py \
#     --html="reports/test_report.html"
# =============================================================================

FROM python:3.13-slim

WORKDIR /app

# Install Python dependencies first (cached layer)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright Chromium (needed for authenticated agent calls)
RUN playwright install chromium --with-deps


# Default ENV vars (can be overridden at runtime or via .env)
ENV PYTHONPATH=/app
ENV TEST_RUN_COMMENT="Running AI test in Docker"
ENV CLOUDFRONT_SECRET_NAME=Test_Automation_Cloudfront
ENV DB_SECRET_NAME=Test_Database_Credentials_Template
ENV TEST_REPORT_NAME=Demo_Sample_Test_In_Docker
ENV S3_REPORT_BUCKET=tdi-ai-test-report-sample
ENV S3_REPORT_PATH=sample/folder/path
ENV SLACK_WEBHOOK_KEY=WEBHOOK_tdi_devprod_cicd_alert
ENV SLACK_SECRET_ARN=arn:aws:secretsmanager:us-west-2:020125249763:secret:SlackConnections-WBnGM3
ENV TEST_ENV=DEV
ENV AWS_REGION=us-west-2


# Copy project source
COPY . .


# reports/ is expected to be volume-mounted so test output is accessible on host
VOLUME ["/app/reports"]

# Flexible entrypoint: .py arg → python, no arg → pipeline default, else → pytest
COPY scripts/docker/docker-entrypoint.sh /app/docker-entrypoint.sh
RUN chmod +x /app/docker-entrypoint.sh
ENTRYPOINT ["/app/docker-entrypoint.sh"]