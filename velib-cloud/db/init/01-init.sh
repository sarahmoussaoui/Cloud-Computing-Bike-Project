#!/bin/bash
# Exécuté une seule fois, à la création du volume PostgreSQL.
# Deux bases séparées (métadonnées Airflow / données Vélib') et trois rôles :
#   airflow       -> base airflow
#   velib_loader  -> propriétaire de la base velib (écrit)
#   velib_web     -> lecture seule (application web)
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<SQL
CREATE ROLE airflow      LOGIN PASSWORD '${AIRFLOW_DB_PASSWORD}';
CREATE ROLE velib_loader LOGIN PASSWORD '${VELIB_LOADER_PASSWORD}';
CREATE ROLE velib_web    LOGIN PASSWORD '${VELIB_WEB_PASSWORD}';
CREATE DATABASE airflow OWNER airflow;
CREATE DATABASE velib   OWNER velib_loader;
SQL

PGPASSWORD="${VELIB_LOADER_PASSWORD}" psql -v ON_ERROR_STOP=1 --username velib_loader --dbname velib \
    -f /schema/schema.sql

PGPASSWORD="${VELIB_LOADER_PASSWORD}" psql -v ON_ERROR_STOP=1 --username velib_loader --dbname velib <<SQL
GRANT USAGE ON SCHEMA public TO velib_web;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO velib_web;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO velib_web;
SQL
