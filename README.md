# Cloud Computing project — Vélib' station map

A map of Vélib' bike-share stations that answers two questions: **where are bikes still available?**
and **which stations regularly run empty?** Business path: **Data Engineer** (recovery after a
loading failure).

- Team: Sarah Moussaoui
- Live application: <http://135.116.71.133>
- Full documentation (architecture, choices, calculation rules, recovery demo): [`docs/DOCUMENTATION.md`](docs/DOCUMENTATION.md)

![Architecture](docs/architecture.svg)

## Repository layout

```
collector/          Azure Function (Timer): collects the Vélib' feeds every minute -> Blob Storage
pipeline/dags/      Airflow DAGs + velib_etl package (idempotent loading, hourly indicators)
pipeline/tests/     Tests (file parsing, end to end on PostgreSQL)
db/                 SQL schema and database role setup
web/                Next.js + Leaflet application (reads the database only)
tools/              Test dataset with known expected results
scripts/            .env generation with random secrets (bash and PowerShell)
docs/               Documentation and architecture diagram
docker-compose.yml  Stack run on the VM: PostgreSQL, Airflow, web application
```

## How it works

**Collection** (`collector/`). An Azure Function with a Timer trigger fetches `station_status.json`
every minute and `station_information.json` every 15 minutes. It archives each raw response,
gzip-compressed, in the Blob Storage container `velib-raw`. The UTC collection time is in the file
name, for example `station_status/dt=2026-12-16/hr=10/station_status_20261216T100700Z.json.gz`.

**Loading and indicators** (`pipeline/`). The Airflow DAG `velib_load` runs every minute. It lists the
lake files, subtracts those already recorded in the `ingested_file` manifest, and loads the rest
(one transaction per file, idempotent). It then recomputes the hourly indicators of the affected
hours: zero-bike rate, average bikes and coverage. If loading stops, files simply wait in the lake
and are loaded automatically at the next run.

**Application** (`web/`). Next.js with a Leaflet map. API routes `/api/stations`,
`/api/stations/[id]/hourly`, `/api/ranking`, `/api/pipeline` and `/api/health` read PostgreSQL only,
with a read-only role.

## Running locally (Docker Compose, without Azure)

Requirements: Docker Desktop, Python 3.12.

PowerShell:

```powershell
.\scripts\make-env.ps1 -Local
python tools/make_test_dataset.py ./local-lake --late
docker compose up -d --build
```

bash:

```bash
./scripts/make-env.sh --local
python3 tools/make_test_dataset.py ./local-lake --late
docker compose up -d --build
```

Then open <http://localhost>, pick a station and the date 01/12/2026. The Airflow UI is on
<http://localhost:8080> (user `admin`, password `AIRFLOW_ADMIN_PASSWORD` in `.env`).

Ports are set in `.env`: `WEB_PORT` (default 80) for the map and `AIRFLOW_UI_PORT` (default 8080)
for Airflow. Change them if those ports are already in use on your machine, for example
`AIRFLOW_UI_PORT=8088`.

Tests. The end-to-end test needs an empty PostgreSQL database given in `TEST_DB_DSN`; it is skipped
otherwise, and it recreates the tables, so never point it at the real database:

```bash
pip install -r pipeline/requirements.txt pytest
TEST_DB_DSN=postgresql://user:pwd@localhost/velib_test pytest pipeline/tests
```

## Deployment on Azure

1. Create the data lake storage account and the `velib-raw` container, then publish the collector:
   `func azure functionapp publish <function-app>` from `collector/`, with the app settings
   `DATALAKE_CONNECTION_STRING` and `DATALAKE_CONTAINER`.
2. Create an Ubuntu VM with Docker and Docker Compose, with port 80 open and SSH restricted to your IP.
3. From any folder of the git repository, package the project and copy it to the VM:

   ```powershell
   git archive --format=tar.gz -o $env:TEMP\velib-deploy.tgz HEAD:velib-cloud
   scp $env:TEMP\velib-deploy.tgz azureuser@<vm-ip>:~/
   ```

4. On the VM:

   ```bash
   mkdir -p ~/velib-cloud && cd ~/velib-cloud
   tar -xzmf ~/velib-deploy.tgz
   ./scripts/make-env.sh "<storage connection string>"   # first deployment only
   docker compose up -d --build
   ```

Useful commands on the VM:

```bash
docker compose ps                              # state of the containers
docker compose run --rm etl backlog 2>/dev/null  # archived and pending files per feed
curl -s localhost/api/pipeline                 # loading delay seen by the application
```

## Data Engineer demonstration

```bash
docker compose stop airflow-scheduler    # loading stops, collection continues
docker compose run --rm etl backlog 2>/dev/null   # pending grows by one file per minute
docker compose start airflow-scheduler   # no upload, no load command
```

Within seconds of the restart, every pending file is loaded with its original collection time and
the map is up to date again. Results of the run on the deployed environment are in
[`docs/DOCUMENTATION.md`](docs/DOCUMENTATION.md#6-data-engineer-path-recovery-after-failure).

## Secrets

`.env`, `local.settings.json` and `.azure.env` hold secrets or personal settings and are never
committed (see `.gitignore`). Use `.env.example` and `collector/local.settings.json.example` as templates.
