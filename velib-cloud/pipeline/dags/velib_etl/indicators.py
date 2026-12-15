"""Indicateurs par station et par heure de collecte.

Une minute est exploitable si le relevé est présent, que num_bikes_available est
renseigné et que la station peut louer (is_renting = 1).

    taux de relevés à zéro vélo = minutes exploitables à 0 vélo / minutes exploitables
    nombre moyen de vélos       = moyenne de num_bikes_available sur les minutes exploitables
    couverture                  = minutes exploitables / 60

On ne recalcule que les heures touchées par les fichiers nouvellement chargés.
L'heure vient de l'horodatage de collecte du fichier : un relevé tardif ou rejoué
corrige donc l'heure où il a été collecté, pas l'heure où il a été chargé.

Contenu :
    _RECOMPUTE                 la requête SQL qui calcule les indicateurs d'une liste d'heures
    recompute_touched_hours()  recalcule les heures touchées par les nouveaux fichiers
    purge_old_minutes()        supprime le détail à la minute trop ancien

Colonnes produites dans station_hourly, pour une station et une heure :
    observed_minutes  minutes où un relevé existe
    usable_minutes    minutes exploitables (c'est la couverture, sur 60)
    zero_minutes      minutes exploitables où il y avait zéro vélo
    zero_rate         zero_minutes / usable_minutes  (NULL si aucune minute exploitable)
    avg_bikes         moyenne des vélos sur les minutes exploitables (NULL de même)
"""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)

_RECOMPUTE = """
INSERT INTO station_hourly (station_id, hour_ts, observed_minutes, usable_minutes,
                            zero_minutes, zero_rate, avg_bikes)
SELECT m.station_id,
       h.hour_ts,
       count(*),
       count(*) FILTER (WHERE m.is_renting = 1 AND m.num_bikes_available IS NOT NULL),
       count(*) FILTER (WHERE m.is_renting = 1 AND m.num_bikes_available = 0),
       (count(*) FILTER (WHERE m.is_renting = 1 AND m.num_bikes_available = 0))::numeric
           / nullif(count(*) FILTER (WHERE m.is_renting = 1 AND m.num_bikes_available IS NOT NULL), 0),
       avg(m.num_bikes_available) FILTER (WHERE m.is_renting = 1 AND m.num_bikes_available IS NOT NULL)
FROM unnest(%s::timestamptz[]) AS h(hour_ts)
JOIN station_status_minute m
  ON m.minute_ts >= h.hour_ts AND m.minute_ts < h.hour_ts + interval '1 hour'
GROUP BY m.station_id, h.hour_ts
"""


def recompute_touched_hours(conn) -> dict:
    """Recalcule les indicateurs des heures concernées par les fichiers nouvellement chargés.

    Étapes, toutes dans UNE transaction :
      1. prendre les fichiers chargés dont le drapeau `aggregated` est faux ;
      2. en déduire la liste des heures de collecte concernées ;
      3. supprimer puis recalculer ces heures dans station_hourly ;
      4. passer le drapeau à vrai.
    Si le programme s'arrête en cours de route, rien n'est validé : le drapeau reste
    faux et l'exécution suivante refait le calcul.
    """
    with conn, conn.cursor() as cur:  # tout ou rien
        cur.execute(
            """SELECT blob_name, date_trunc('hour', collected_at, 'UTC')
               FROM ingested_file
               WHERE feed = 'station_status' AND status = 'loaded' AND NOT aggregated
               FOR UPDATE"""
        )
        todo = cur.fetchall()
        if not todo:
            return {"files": 0, "hours": 0}
        names = [name for name, _ in todo]
        hours = sorted({hour for _, hour in todo})
        cur.execute("DELETE FROM station_hourly WHERE hour_ts = ANY(%s::timestamptz[])", (hours,))
        cur.execute(_RECOMPUTE, (hours,))
        rows = cur.rowcount
        cur.execute("UPDATE ingested_file SET aggregated = true WHERE blob_name = ANY(%s)", (names,))
    stats = {"files": len(names), "hours": len(hours), "rows": rows,
             "first_hour": hours[0].isoformat(), "last_hour": hours[-1].isoformat()}
    log.info("Indicateurs recalculés %s", stats)
    return stats


def purge_old_minutes(conn, retention_days: int) -> int:
    """Le détail à la minute est borné ; les indicateurs horaires sont conservés."""
    if retention_days <= 0:
        return 0
    with conn, conn.cursor() as cur:
        cur.execute(
            "DELETE FROM station_status_minute WHERE minute_ts < now() - make_interval(days => %s)",
            (retention_days,),
        )
        return cur.rowcount
