"""ClickHouse и Docker-настройки DAG'ов ChurnLens."""
import os
from pathlib import Path

from airflow.providers.docker.operators.docker import DockerOperator
from docker.types import Mount

TABLES = ("clients", "churn_events", "activity_daily", "invoices", "support_tickets", "product_monthly")
SQL = Path(__file__).parent / "sql" / "raw_tables.sql"
META = Path("/opt/airflow/data/raw/_meta.json")
DOCKER = dict(docker_url="unix://var/run/docker.sock", auto_remove="success",
              mount_tmp_dir=False, force_pull=False)


def ch():
    import clickhouse_connect

    return clickhouse_connect.get_client(
        host=os.environ["CLICKHOUSE_HOST"], port=int(os.environ["CLICKHOUSE_PORT"]),
        username=os.environ["CLICKHOUSE_USER"], password=os.environ["CLICKHOUSE_PASSWORD"],
        send_receive_timeout=600)


def ddl(client, suffix):
    for statement in SQL.read_text(encoding="utf-8").replace("{suffix}", suffix).split(";"):
        body = "\n".join(line for line in statement.splitlines() if not line.strip().startswith("--")).strip()
        if body:
            client.command(body)


def dbt_build(command):
    return DockerOperator(
        task_id="dbt_build",
        image="churnlens/dbt:1.0",
        command=command,
        network_mode="churnlens",
        environment={key: os.environ[key] for key in
                     ("CLICKHOUSE_HOST", "CLICKHOUSE_PORT", "CLICKHOUSE_USER", "CLICKHOUSE_PASSWORD")},
        mounts=[Mount(source=f"{os.environ['HOST_PROJECT_DIR']}/dbt", target="/dbt", type="bind")],
        **DOCKER,
    )
