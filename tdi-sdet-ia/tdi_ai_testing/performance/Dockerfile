# Lean image for tdi_ai_testing/performance/load_distributed.py's ECS Fargate
# workers.
#
# Build (from any directory containing <LOCUST_BASE_DIR> and
# <PERFORMANCE_BASE_DIR>) — requires BuildKit's additional-context support,
# so build via setup.sh (which supplies it) rather than a bare `docker build`:
#   docker build -f tdi_ai_testing/performance/Dockerfile \
#     --build-context tdi_ai_testing_src=<path to the tdi_ai_testing package dir> \
#     --build-arg AGENT_NAME=<agent> \
#     -t <repo>:<tag> .

FROM python:3.13-slim

ARG AGENT_NAME=external_cs
ARG QUERIES_SOURCE=testdata/load_queries.json
ARG LOCUST_BASE_DIR=bot_tests/${AGENT_NAME}/locust
ARG PERFORMANCE_BASE_DIR=bot_tests/${AGENT_NAME}/performance

RUN pip install --no-cache-dir aiohttp boto3 jsonschema pyyaml python-dotenv requests

COPY --from=tdi_ai_testing_src . /pkgs/tdi_ai_testing/
ENV PYTHONPATH=/pkgs

COPY ${LOCUST_BASE_DIR}/load_profile.yml /mnt/load_profile.yml
COPY ${LOCUST_BASE_DIR}/${QUERIES_SOURCE} /mnt/load_queries.json
COPY ${PERFORMANCE_BASE_DIR}/load_worker.py /worker/load_worker.py

ENTRYPOINT ["python"]