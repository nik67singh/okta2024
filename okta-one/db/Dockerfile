FROM public.ecr.aws/docker/library/python:3.12-slim

WORKDIR /app

COPY db/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY db/alembic.ini .
COPY db/migrations/ migrations/

RUN useradd -m -u 1001 migrator
USER migrator

ENTRYPOINT ["alembic", "upgrade", "head"]
