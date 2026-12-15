"""DAG de maintenance : purge quotidienne du détail à la minute (RETENTION_DAYS)."""
from __future__ import annotations

import pendulum
from airflow.sdk import dag, task


@dag(
    dag_id="velib_maintenance",
    schedule="17 3 * * *",
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=False,
    tags=["velib"],
    doc_md=__doc__,
)
def velib_maintenance():
    @task
    def purge_old_minutes() -> int:
        from velib_etl import runner

        return runner.run_purge()

    purge_old_minutes()


velib_maintenance()
