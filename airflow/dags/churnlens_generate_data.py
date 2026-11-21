"""generate (контейнер генератора) → load_raw (ClickHouse raw) → validate → dbt_build (контейнер dbt)."""
import json
import os

import pendulum
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.sdk import Param, dag, task
from docker.types import Mount

from churnlens_common import DOCKER, META, TABLES, ch, dbt_build, ddl

HOST = os.environ["HOST_PROJECT_DIR"]          # пути для монтирования — на хосте


@dag(
    dag_id="churnlens_generate_data",
    schedule=None,
    start_date=pendulum.datetime(2026, 11, 1, tz="Europe/Moscow"),
    catchup=False,
    max_active_runs=1,
    tags=["churnlens"],
    params={"n_clients": Param(5000, type="integer", minimum=100),
            "seed": Param(42, type="integer")},
)
def churnlens_generate_data():
    generate = DockerOperator(
        task_id="generate",
        image="churnlens/generator:1.0",
        command=["--out", "/data/out", "--clients", "{{ params.n_clients }}", "--seed", "{{ params.seed }}"],
        network_mode="none",
        user=f"{os.environ['AIRFLOW_UID']}:0",
        mounts=[Mount(source=f"{HOST}/data/raw", target="/data/out", type="bind")],
        **DOCKER,
    )

    @task
    def load_raw():
        c = ch()
        ddl(c, "")
        for t in TABLES:
            c.command(f"DROP TABLE IF EXISTS raw.{t}_new")
        ddl(c, "_new")
        for t in TABLES:
            c.command(f"INSERT INTO raw.{t}_new SELECT * FROM file('raw/{t}.csv.gz', 'CSVWithNames')")
            c.command(f"EXCHANGE TABLES raw.{t} AND raw.{t}_new")
            c.command(f"DROP TABLE raw.{t}_new")
        return {t: int(c.command(f"SELECT count() FROM raw.{t}")) for t in TABLES}

    @task
    def validate(counts: dict):
        expected = json.loads(META.read_text())["rows"]
        bad = {t: (counts[t], expected[t]) for t in TABLES if counts[t] != expected[t]}
        if bad:
            raise ValueError(f"raw ≠ генератор: {bad}")

    loaded = load_raw()
    generate >> loaded
    validate(loaded) >> dbt_build(["build"])


churnlens_generate_data()
