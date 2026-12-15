#!/usr/bin/env bash
# Génère .env avec des secrets aléatoires.
#   ./scripts/make-env.sh "<chaîne de connexion du compte de stockage>"   # déploiement Azure
#   ./scripts/make-env.sh --local                                          # essai local, sans Azure
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -f .env ]]; then
  echo ".env existe déjà : supprimez-le d'abord si vous voulez le régénérer." >&2
  exit 1
fi
if [[ $# -ne 1 ]]; then
  echo "Usage : $0 \"<chaîne de connexion>\"   ou   $0 --local" >&2
  exit 1
fi

rand() { openssl rand -hex 24; }
backend=azure; conn="$1"
if [[ "$1" == "--local" ]]; then backend=local; conn=""; fi

umask 077
cat > .env <<ENV
POSTGRES_PASSWORD=$(rand)
AIRFLOW_DB_PASSWORD=$(rand)
VELIB_LOADER_PASSWORD=$(rand)
VELIB_WEB_PASSWORD=$(rand)
AIRFLOW_ADMIN_PASSWORD=$(openssl rand -hex 12)
AIRFLOW_FERNET_KEY=$(openssl rand -base64 32 | tr '+/' '-_')
AIRFLOW_JWT_SECRET=$(rand)
LAKE_BACKEND=${backend}
DATALAKE_CONNECTION_STRING='${conn}'
DATALAKE_CONTAINER=velib-raw
LOOKBACK_DAYS=7
MAX_FILES_PER_RUN=200
RETENTION_DAYS=45
ENV
mkdir -p local-lake
echo ".env créé. Mot de passe de l'interface Airflow (utilisateur admin) :"
grep AIRFLOW_ADMIN_PASSWORD .env | cut -d= -f2
