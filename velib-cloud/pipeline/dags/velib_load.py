"""DAG de chargement : data lake -> PostgreSQL -> indicateurs horaires.

Planifié chaque minute, sans rattrapage (catchup=False) : après une interruption,
UNE seule exécution suffit à traiter tout l'arriéré, parce que la file d'attente
est recalculée à partir de l'état du lake et non à partir des exécutions manquées.
"""
from __future__ import annotations

import datetime as dt

import pendulum
from airflow.sdk import dag, task


@dag(
    dag_id="velib_load",
    schedule="* * * * *",
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=dt.timedelta(minutes=15),  # une exécution bloquée ne retient pas les suivantes
    is_paused_upon_creation=False,
    default_args={"retries": 0, "execution_timeout": dt.timedelta(minutes=10)},
    tags=["velib"],
    doc_md=__doc__,
)
def velib_load():
    @task
    def load_station_information() -> dict:
        from velib_etl import runner

        return runner.run_load("station_information")

    @task
    def load_station_status() -> dict:
        from velib_etl import runner

        return runner.run_load("station_status")

    @task
    def compute_hourly_indicators() -> dict:
        from velib_etl import runner

        return runner.run_indicators()

    load_station_information()
    load_station_status() >> compute_hourly_indicators()


velib_load()
