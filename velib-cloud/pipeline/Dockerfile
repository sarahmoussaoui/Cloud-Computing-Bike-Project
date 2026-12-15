# Image Airflow officielle + les deux bibliothèques utilisées par velib_etl.
ARG AIRFLOW_VERSION=3.4.1
FROM apache/airflow:${AIRFLOW_VERSION}
COPY requirements.txt /requirements.txt
RUN pip install --no-cache-dir -r /requirements.txt
