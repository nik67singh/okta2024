-- Local-dev only: bootstrap the okta-one cluster's two logical DBs.
--
-- The postgres docker-entrypoint creates POSTGRES_USER + POSTGRES_DB
-- (= agent / agent) automatically. This file runs once on first boot
-- (mounted into /docker-entrypoint-initdb.d/) to add the `middleware`
-- user and DB so both alembic chains have their target locally.
--
-- In production these users + DBs are provisioned by SRE on the
-- okta-one Aurora cluster with IAM auth; locally we use static creds.

CREATE USER middleware WITH PASSWORD 'localpass';
CREATE DATABASE middleware OWNER middleware;
GRANT ALL PRIVILEGES ON DATABASE middleware TO middleware;
