# Vélib' station map — project documentation

**Cloud Computing project · Data Engineer path**
Team: Sarah Moussaoui · Deployed application: <http://135.116.71.133>

## 1. What the project does

A bike-share operator needs to know where to intervene. The application answers two questions:

- **Where are bikes still available?** A map shows every station with the number of bikes in the latest loaded reading, the time Vélib' last updated it (`last_reported`) and its state.
- **Which stations regularly run empty?** For each station and each hour, the pipeline computes the share of readings with zero bikes and the average number of bikes, always shown with their coverage. A ranking lists the stations most often empty over the last 24 hours or 7 days.

Chosen path: **Data Engineer**. Loading into the database can be interrupted and restored without losing data and without manual action (section 6).

## 2. Architecture

![Architecture diagram](architecture.svg)

```mermaid
flowchart LR
    V["Vélib' API (GBFS)"] -->|"GET every minute"| F["Azure Functions<br/>Timer trigger"]
    F -->|"raw response .json.gz"| B[("Blob Storage<br/>velib-raw")]
    subgraph VM["Azure Linux VM — Docker Compose"]
        A["Airflow<br/>DAG velib_load"] -->|"idempotent load<br/>+ indicators"| P[("PostgreSQL")]
        W["Next.js + Leaflet"] -->|"SQL, read-only"| P
    end
    A -->|"lists and reads pending files"| B
    U["Operator"] -->|HTTP| W
```

The system is split into two halves that only communicate through storage:

| Step | Component | Role |
|---|---|---|
| 1. Collection | Azure Functions, Timer trigger (`collector/`) | Every minute, calls `station_status.json` and archives the response. Every 15 minutes, does the same for `station_information.json`. |
| 2. Archive | Azure Blob Storage, container `velib-raw` | Raw data lake: one file per collection, never modified. |
| 3. Loading | Airflow, DAG `velib_load` (`pipeline/`) | Every minute, loads the files not yet in the database. |
| 4. Computation | Same DAG, task `compute_hourly_indicators` | Recomputes the indicators of the hours that received new readings. |
| 5. Presentation | Next.js + Leaflet (`web/`) | Map and indicators. Reads PostgreSQL only. |

PostgreSQL, Airflow and the application run on an Azure Linux VM under Docker Compose. Collection runs in a managed service, so **it does not depend on the VM**. This decoupling is what makes recovery possible.

**Deployed resources** (resource group `rg-velib`):

| Resource | Name | Region | Notes |
|---|---|---|---|
| Storage account (data lake) | `stveliblake73169` | France Central | Container `velib-raw` |
| Function App | `func-velib-73169` | France Central | Flex Consumption plan, Python 3.12 |
| Storage account (Function runtime) | `stvelibfunc73169` | France Central | Required by the Functions runtime |
| Virtual machine | `vm-velib` | Sweden Central | Standard_B2ls_v2 (2 vCPU, 4 GB RAM), Ubuntu 24.04, 64 GB disk, 2 GB swap |

The VM is in Sweden Central because no suitable VM size was available in France Central on the student subscription (`SkuNotAvailable`). The Function and the data lake stay in France Central. The VM reads the lake across regions, which only adds a few milliseconds per file.

## 3. Justification of technical choices

| Choice | Why | Alternative rejected |
|---|---|---|
| **Azure Functions + Timer** for collection | Per-minute scheduling with no server to maintain, near-zero cost at this volume, and above all independence from the VM: a loader failure loses no reading. | A `cron` job or a DAG on the VM: collection would stop with the VM, and a reading that isn't collected is lost forever (the API only returns the present moment). |
| **Raw archive, bytes unchanged, gzip-compressed** | We keep exactly what Vélib' returned, so data can be reloaded or recomputed later with different rules. Gzip is lossless and shrinks the volume (one response is about 0.47 MB, almost 670 MB per day uncompressed). | Storing only transformed data: any transformation error would be irreversible. |
| **Collection timestamp in the file name** (`station_status_20261214T175003Z.json.gz`, UTC) and in blob metadata | The timestamp travels with the file, even when copied or replayed. The loader never uses the clock to date a reading. | Dating at load time: wrong as soon as loading is late or replayed. |
| **Partitions `dt=YYYY-MM-DD/hr=HH/`** | Listing a few days is enough to find recent files, so listing cost doesn't grow with history. | A flat folder: listing gets slower every day. |
| **Airflow** for loading | Scheduling, a log for every run, retries and monitoring in a UI. `max_active_runs=1` guarantees a single load at a time. | A Function triggered by Blob events: a lost event or a failed Function leaves a silent gap, and a catch-up mechanism would be needed anyway. |
| **Queue derived from state**, not from events | On each run: files in the lake minus files recorded in the `ingested_file` manifest. No cursor to keep up to date, no message that must not be lost. | A message queue (Queue Storage): one more component, and one more state to repair after an incident. |
| **Two-stage transformation** | *Before* loading: only the minimum (decompress, flatten the JSON into typed rows, derive the collection minute). *After* loading: all business rules in SQL (usable minute, rate, average, coverage). Rules can change without reloading files, and the indicator SQL can be read and checked directly. Raw JSON isn't duplicated in the database: it stays in the lake. | Transforming everything in Python before loading: rules buried in code, no recomputation without replaying files. |
| **PostgreSQL** | Modest volume (about 1,500 stations × 1,440 minutes per day), and we need primary keys, `ON CONFLICT` for idempotence, and transactions. Hosted on the VM to stay within the student credit. | Azure Database for PostgreSQL: more robust (backups, high availability) but costly for this project. |
| **Next.js only, no FastAPI** | The API routes only read the database, and Next.js Route Handlers are enough. One service to build, deploy and monitor. FastAPI would make sense to serve a model (Data Scientist path). | Next.js + FastAPI: one more container and network boundary, with no benefit here. |
| **Leaflet with canvas rendering** | About 1,500 markers drawn on a single canvas: smooth, with no clustering that would hide empty stations. | DOM markers: slow at this count. |
| **One VM + Docker Compose** | Required by the assignment, identical locally and in the cloud, one deployment command. | Kubernetes or App Service: disproportionate. |
| **Burstable B-series VM** | Cheapest size that runs PostgreSQL, Airflow and Next.js together. The VM can be deallocated when not in use, since collection keeps running without it. | Larger general-purpose sizes: unnecessary cost on student credit. |

**Security.** Only port 80 is open to the public, and SSH is restricted to the developer's IP address by a network security group rule. The Airflow UI and PostgreSQL listen only on the VM's `127.0.0.1` and are reached through an SSH tunnel. There are three separate PostgreSQL roles: `airflow` (metadata), `velib_loader` (writes data) and `velib_web` (read-only, used by the application). Secrets are generated randomly into a `.env` file that is never committed. URL parameters are validated, and all SQL queries are parameterised.

## 4. Data model

| Table | Key | Content |
|---|---|---|
| `ingested_file` | `blob_name` | Manifest: one row per lake file, with `collected_at` (collection), `feed_last_updated` (Vélib'), `loaded_at` (loading), status `loaded` or `rejected`, and the `aggregated` flag. |
| `station` | `station_id` | Reference data: name, code, coordinates, capacity. |
| `station_status_minute` | `(station_id, minute_ts)` | One reading per station per **collection minute**. Keeps `collected_at` (our collection time) and `last_reported` (Vélib's update time), plus the source file name. |
| `station_hourly` | `(station_id, hour_ts)` | Indicators per station and hour: observed, usable and zero minutes, rate, average. |
| `station_latest` (view) | — | Latest loaded reading for each station in the reference data, with its state. |

All timestamps are stored in UTC (`timestamptz`) and displayed in Paris time.

## 5. Indicators: calculation rules

Computed per station and per collection hour, from `station_status.json` only.

- **Usable minute**: the reading exists, `num_bikes_available` is filled in, and `is_renting = 1`.
- **Zero-bike rate** = usable minutes with `num_bikes_available = 0` ÷ usable minutes.
- **Average bikes** = mean of `num_bikes_available` over usable minutes.
- **Coverage** = usable minutes out of 60, always shown next to the indicators.
- **No usable minute**: the application shows "données insuffisantes" and coverage 0/60.
- **Hour not started yet**: the hourly table shows "à venir" and no coverage, so a future hour is never confused with missing data.

Example from the assignment, checked by the tests: 12 usable minutes, 3 of them with zero bikes, give a rate of 25% and coverage of 12/60.

| Edge case | Handling |
|---|---|
| Two readings in the same minute | The primary key `(station_id, minute_ts)` allows only one. The one with the latest collection timestamp wins, whatever the load order. |
| Missing minute | Nothing is invented: the hour counts at most 59 minutes and the coverage shows it. |
| Late or replayed reading | Attached to its **collection** hour (read from the file name). Loading flags that hour and only its indicator is recomputed. |
| Station not renting | The minute isn't usable: it counts in neither the numerator nor the denominator. |
| Corrupt file | Recorded in the manifest as `rejected` with the reason. It doesn't block the following files. |
| Current hour | Computed on the minutes received so far. The coverage (for example 17/60) shows it's partial. |

**States shown on the map** (latest loaded reading):

| State | Condition | Display |
|---|---|---|
| Bikes available | `is_renting = 1` and at least one bike | Green (orange for 2 bikes or fewer) |
| Open, zero bikes | `is_renting = 1` and `num_bikes_available = 0` | Red |
| Not renting | `is_renting = 0` or `is_installed = 0` | Dark grey |
| Unknown | Station in the reference data but missing from the latest reading, or fields not filled in | White, dotted outline |

The header shows the time of the latest loaded reading and turns red when it is more than 5 minutes old, so the user always knows how fresh the figures are.

## 6. Data Engineer path: recovery after failure

**Question: how do we recover from a failure?**

### Mechanism

1. **Collection and loading are decoupled.** When loading stops, the Function keeps archiving one file per minute in the lake.
2. **The queue is derived from state.** On each run, the DAG lists the lake files (partitions of the last 7 days, setting `LOOKBACK_DAYS`, plus the `replay/` zone) and removes those already recorded in `ingested_file`. What remains is loaded in collection order.
3. **One file = one transaction.** A file's rows and its manifest row are committed together. After a crash, a file is either fully loaded or still pending, never half-loaded.
4. **Loading is idempotent.** Reloading a file changes nothing (`ON CONFLICT`), so a retry cannot create duplicates.
5. **Indicators follow.** Each loaded file carries an `aggregated = false` flag. The computation task recomputes the affected collection hours and sets the flag in the same transaction. If a stop happens between loading and computation, the next run catches up.
6. **A single run is enough.** The DAG runs every minute with `catchup=False`. On restart, Airflow doesn't replay the missed runs. It starts one run, which drains the backlog (at most 200 files per run, setting `MAX_FILES_PER_RUN`, with the rest the next minute).

### Demonstration on the deployed environment

| Step | Action | What we observe |
|---|---|---|
| 1 | `docker compose stop airflow-scheduler` | Loading stops. |
| 2 | Wait at least 3 minutes | The lake still receives one file per minute. `docker compose run --rm etl backlog` shows the number of pending files growing. The map header turns red after 5 minutes. |
| 3 | `docker compose start airflow-scheduler` | No file re-uploaded, no load command run. |
| 4 | Wait one to two minutes | The backlog drops to zero, the map is up to date again, and in `ingested_file` the files collected during the outage all have a `loaded_at` after the restart but keep their original `collected_at`. |

**Result observed on 16 December 2026** (times in UTC; Paris time is UTC+1):

- The loader was stopped just after the 10:05 file was loaded, and restarted at **10:19:47** (scheduler start time reported by Docker).
- The collector kept archiving during the outage. **14 `station_status` files** (collected 10:06 to 10:19) were pending, growing by one per minute. The map header turned red.
- All 14 files were loaded at **10:19:56–10:19:57, within 10 seconds of the restart**, in a single run, with no manual action.
- Each file kept its original collection minute. The delay between collection and loading is 12 min 56 s for the 10:07 file, falling to 57 s for the 10:19 file. From 10:20, loading returned to its normal 1–3 second delay.
- After recovery, `backlog` reported 0 pending files for both feeds (2,308 `station_status` and 154 `station_information` files archived), and no rejected file.
- The hourly indicators have no hole: the 10:00 UTC hour has the same coverage per station as the hours around it.

Extract from `ingested_file` after recovery:

```
 collected_utc | loaded_utc |  delay
---------------+------------+----------
 10:21:00      | 10:21:02   | 00:00:02
 10:20:00      | 10:20:02   | 00:00:02
 10:19:00      | 10:19:57   | 00:00:57
 10:18:00      | 10:19:57   | 00:01:57
 10:17:00      | 10:19:57   | 00:02:57
 ...
 10:08:00      | 10:19:56   | 00:11:56
 10:07:00      | 10:19:56   | 00:12:56
```

### Guarantees and limits

- No archived reading is lost or counted twice, whenever and however long the stop lasts, as long as it is shorter than `LOOKBACK_DAYS` (7 days by default; beyond that, raise the setting during the catch-up). Files placed in `replay/<feed>/` are always picked up, whatever their age.
- If **collection** itself fails (Vélib' API unavailable), that minute doesn't exist and can't be rebuilt. It shows up as lower coverage, never as an invented value.
- Loading stops at the first technical error (network, database) and retries the next minute. An unreadable file is set aside and recorded.

## 7. Results of the common core

Figures from the deployed environment on 16 December 2026:

- **Collection**: one `station_status` file every minute since 14 December, about 20:08 UTC, with no gap; `station_information` every 15 minutes.
- **Coverage**: 1,525 stations per hour in `station_hourly`, with an average of 59.1 usable minutes out of 60. The 1,525 include 22 stations that weren't renting and show "données insuffisantes" in every hour.
- **Freshness**: in normal operation, a file is loaded 1 to 3 seconds after it is collected, so the map is never more than about a minute behind.
- **Map**: stations coloured by state, a per-station hourly table with zero-bike rate, average bikes and coverage, and a ranking of the stations most often empty.

## 8. Tests and verification

- `pipeline/tests/test_parse.py`: reading files (real Vélib' format, gzip, corrupt file, timestamp).
- `pipeline/tests/test_pipeline.py`: end to end on a real PostgreSQL database, with the dataset from `tools/make_test_dataset.py`. It reproduces the cases from the assignment (station at zero bikes, missing minute, late reading) and adds a duplicate, a station not renting and a corrupt file.

All 7 tests pass. Expected and obtained results for the simulated hour (1 December 2026, 11:00 Paris time):

| Station | Coverage | Zero-bike rate | Average |
|---|---|---|---|
| 1001 control | 59/60 | 0% | 5.03 |
| 1002 often empty | 59/60 | 25.4% | 2.98 |
| 1003 not renting | 0/60 | données insuffisantes | — |
| 1004 assignment example | 12/60 | 25% | 1.50 |
| 1006 missing values | 49/60 | 0% | 3.00 |

The tests also check idempotence (rerunning changes nothing), catch-up over several runs, and recovery after a stop between loading and computation.

## 9. Deployment and operations

1. **Azure resources**: a resource group, the lake storage account with container `velib-raw`, a Python Function App (Flex Consumption) with the settings `DATALAKE_CONNECTION_STRING` and `DATALAKE_CONTAINER`, and an Ubuntu VM with Docker and Docker Compose.
2. **Collector**: `func azure functionapp publish func-velib-73169` from `collector/`.
3. **VM stack**: the repository is packaged with `git archive --format=tar.gz -o velib-deploy.tgz HEAD:velib-cloud`, copied with `scp` and extracted in `~/velib-cloud`. `scripts/make-env.sh "<connection string>"` generates `.env`, then `docker compose up -d --build` starts PostgreSQL, Airflow and the web application.

- **Monitoring**: Airflow UI (SSH tunnel), `/api/pipeline` route (loading delay), `docker compose run --rm etl backlog` (pending files per feed), Function logs in Application Insights.
- **Volume**: about 2 million rows per day in `station_status_minute`. A daily purge (DAG `velib_maintenance`, `RETENTION_DAYS = 45`) bounds the per-minute detail. Hourly indicators and raw files are kept.
- **Cost**: the VM is deallocated when not needed (`az vm deallocate`). Collection keeps running, and on restart the loader catches up on everything archived in the meantime, with the same mechanism as in section 6.

## 10. Limits and possible improvements

- Replace the storage connection string with **managed identities** (already supported by the code through `DATALAKE_ACCOUNT_URL`).
- Serve the application over **HTTPS** with a domain name (Caddy or Nginx proxy).
- **Alert** when the loading delay or the rate of rejected files exceeds a threshold.
- Back up PostgreSQL or move to a managed database. The database can in any case be rebuilt from the lake.
- Partition `station_status_minute` by month if the retained history grows.
