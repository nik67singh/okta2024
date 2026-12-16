# Open WebUI branded derivative image (DPE-647).
# Keeps upstream Open WebUI as the base, applies dest ops tools, branding,
# and the genai retention/cancellation backports.
# Slim context (see scripts/build-openwebui-brand.sh): branding/ + scripts/ + patches/.

ARG OPENWEBUI_VERSION=v0.11.4
ARG OPENWEBUI_BASE_IMAGE=ghcr.io/open-webui/open-webui:${OPENWEBUI_VERSION}
FROM ${OPENWEBUI_BASE_IMAGE}

USER root

ARG OPENWEBUI_BRAND_VERSION=brand.32
ARG OPENWEBUI_PROFILE_TOOLS=false

ENV BRAND_ROOT=/app/openwebui-brand \
    OPENWEBUI_ROOT=/app \
    OPENWEBUI_BRAND_ENABLED=true \
    OPENWEBUI_BRAND_STRICT=true \
    OPENWEBUI_BRAND_VERSION=${OPENWEBUI_BRAND_VERSION}

# Ops Jobs (gallery / model-settings / IAM URL) need curl, jq, psql, boto3.
# Upstream image is Debian-based; fall back to apk if that ever changes.
RUN set -eux; \
    if command -v apt-get >/dev/null 2>&1; then \
      apt-get update; \
      apt-get install -y --no-install-recommends curl jq postgresql-client; \
      rm -rf /var/lib/apt/lists/*; \
    elif command -v apk >/dev/null 2>&1; then \
      apk add --no-cache curl jq postgresql-client; \
    else \
      echo "WARN: could not install curl/jq/psql" >&2; \
    fi; \
    pip install --no-cache-dir boto3

COPY branding/openwebui-brand /app/openwebui-brand
COPY scripts/patch-openwebui-brand.sh /usr/local/bin/patch-openwebui-brand.sh
COPY scripts/verify-openwebui-brand.sh /usr/local/bin/verify-openwebui-brand.sh
COPY patches /opt/openwebui-patches

RUN if [ "$OPENWEBUI_PROFILE_TOOLS" = true ]; then pip install --no-cache-dir memray==1.19.1 lz4==4.4.4; fi

RUN python /opt/openwebui-patches/apply_task_retention.py \
    && python /opt/openwebui-patches/apply_dependency_cancellation.py \
    && chmod 0755 /usr/local/bin/patch-openwebui-brand.sh /usr/local/bin/verify-openwebui-brand.sh \
    && /usr/local/bin/patch-openwebui-brand.sh \
    && /usr/local/bin/verify-openwebui-brand.sh
