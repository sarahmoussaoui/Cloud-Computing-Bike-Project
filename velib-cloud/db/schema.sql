-- =============================================================================
-- Schéma de la base « velib » (PostgreSQL)
-- =============================================================================
-- Ce fichier crée toutes les tables de données du projet. Il peut être rejoué sans
-- risque : chaque objet est créé avec IF NOT EXISTS / OR REPLACE.
--
-- Vue d'ensemble :
--   ingested_file          manifeste : un fichier du data lake par ligne (chargé ou rejeté)
--   station                référentiel des stations (nom, coordonnées)
--   station_status_minute  relevés : une ligne par station et par minute de collecte
--   station_hourly         indicateurs : une ligne par station et par heure
--   station_latest (vue)   dernier relevé chargé de chaque station, pour la carte
--
-- Qui écrit quoi :
--   load.py        -> ingested_file, station, station_status_minute
--   indicators.py  -> station_hourly (et le drapeau ingested_file.aggregated)
--   l'application  -> lecture seule
--
-- Deux horodatages à ne pas confondre :
--   collected_at   instant où NOUS avons interrogé l'API (vient du nom du fichier)
--   last_reported  instant de dernière mise à jour annoncé par Vélib' pour la station
--
-- Toutes les dates sont en timestamptz : stockées en UTC, converties en heure de
-- Paris à l'affichage.
-- =============================================================================

-- Manifeste : un fichier du data lake = une ligne. C'est lui qui rend le
-- chargement idempotent et qui permet la reprise automatique.
CREATE TABLE IF NOT EXISTS ingested_file (
    blob_name          text PRIMARY KEY,
    feed               text        NOT NULL,
    collected_at       timestamptz,              -- horodatage de collecte (nom du fichier)
    feed_last_updated  timestamptz,              -- lastUpdatedOther fourni par Vélib'
    status             text        NOT NULL CHECK (status IN ('loaded', 'rejected')),
    row_count          integer     NOT NULL DEFAULT 0,
    error              text,
    loaded_at          timestamptz NOT NULL DEFAULT now(),  -- heure de chargement (≠ collecte)
    aggregated         boolean     NOT NULL DEFAULT false   -- indicateurs recalculés ?
);
CREATE INDEX IF NOT EXISTS ingested_file_feed_collected_idx ON ingested_file (feed, collected_at DESC);
CREATE INDEX IF NOT EXISTS ingested_file_to_aggregate_idx ON ingested_file (feed) WHERE NOT aggregated;

-- Référentiel des stations (station_information.json).
CREATE TABLE IF NOT EXISTS station (
    station_id         bigint PRIMARY KEY,
    station_code       text,
    name               text             NOT NULL,
    lat                double precision NOT NULL,
    lon                double precision NOT NULL,
    capacity           integer,
    info_collected_at  timestamptz      NOT NULL
);

-- Relevés (station_status.json) : au plus une observation par station et par minute.
CREATE TABLE IF NOT EXISTS station_status_minute (
    station_id           bigint      NOT NULL,
    minute_ts            timestamptz NOT NULL,   -- minute de COLLECTE
    collected_at         timestamptz NOT NULL,   -- horodatage de collecte exact
    last_reported        timestamptz,            -- horodatage fourni par Vélib'
    num_bikes_available  integer,
    num_mechanical       integer,
    num_ebike            integer,
    num_docks_available  integer,
    is_installed         smallint,
    is_renting           smallint,
    is_returning         smallint,
    blob_name            text        NOT NULL,   -- traçabilité vers le fichier brut
    PRIMARY KEY (station_id, minute_ts)
);
CREATE INDEX IF NOT EXISTS station_status_minute_ts_idx ON station_status_minute (minute_ts);

-- Indicateurs par station et par heure de collecte.
CREATE TABLE IF NOT EXISTS station_hourly (
    station_id        bigint      NOT NULL,
    hour_ts           timestamptz NOT NULL,
    observed_minutes  integer     NOT NULL,      -- minutes avec un relevé
    usable_minutes    integer     NOT NULL,      -- minutes exploitables (couverture = n/60)
    zero_minutes      integer     NOT NULL,      -- minutes exploitables à zéro vélo
    zero_rate         numeric,                   -- NULL si aucune minute exploitable
    avg_bikes         numeric,                   -- NULL si aucune minute exploitable
    computed_at       timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (station_id, hour_ts)
);
CREATE INDEX IF NOT EXISTS station_hourly_hour_idx ON station_hourly (hour_ts);

-- Dernier relevé chargé, toutes stations du référentiel comprises.
-- state : available | empty (peut louer, 0 vélo) | closed (location fermée) | unknown
CREATE OR REPLACE VIEW station_latest AS
WITH snap AS (SELECT max(minute_ts) AS minute_ts FROM station_status_minute)
SELECT s.station_id,
       s.station_code,
       s.name,
       s.lat,
       s.lon,
       s.capacity,
       m.collected_at,
       m.last_reported,
       m.num_bikes_available,
       m.num_mechanical,
       m.num_ebike,
       m.num_docks_available,
       m.is_installed,
       m.is_renting,
       m.is_returning,
       CASE
           WHEN m.station_id IS NULL                         THEN 'unknown'  -- absente du dernier relevé
           WHEN m.is_installed = 0 OR m.is_renting = 0       THEN 'closed'
           WHEN m.is_renting IS NULL
                OR m.num_bikes_available IS NULL             THEN 'unknown'  -- état non renseigné
           WHEN m.num_bikes_available = 0                    THEN 'empty'
           ELSE 'available'
       END AS state
FROM station s
LEFT JOIN snap ON true
LEFT JOIN station_status_minute m
       ON m.station_id = s.station_id AND m.minute_ts = snap.minute_ts;
