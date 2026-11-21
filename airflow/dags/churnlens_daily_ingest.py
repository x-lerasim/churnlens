"""Один ручной запуск открывает один день заранее сгенерированной истории."""
import json
from datetime import date, timedelta

import pendulum
from airflow.sdk import Param, dag, get_current_context, task

from churnlens_common import META, TABLES, ch, dbt_build, ddl

DAY = timedelta(days=1)
STATE = "ingest.daily_runs"
SUFFIX = "_daily_next"


def date_literal(value):
    return f"toDate('{value.isoformat()}')"


def publish_raw(client, data_through):
    cutoff = date_literal(data_through)
    next_day = date_literal(data_through + DAY)
    # Даты закрытия/оплаты становятся видны только после наступления события.
    extracts = {
        "clients": ("*", f"signup_date <= {cutoff}"),
        "churn_events": ("*", f"churn_date <= {cutoff}"),
        "activity_daily": ("*", f"event_date <= {cutoff}"),
        "invoices": (
            f"* REPLACE (if(paid_date <= {cutoff}, paid_date, NULL) AS paid_date, "
            "CAST(NULL AS Nullable(UInt8)) AS failed_attempts)",
            f"period_start <= {cutoff}",
        ),
        "support_tickets": (
            f"* REPLACE (if(resolved_at < {next_day}, resolved_at, NULL) AS resolved_at, "
            f"if(resolved_at < {next_day}, csat, NULL) AS csat)",
            f"created_at < {next_day}",
        ),
        "product_monthly": (
            "*",
            f"month_start <= {cutoff} AND client_id IN (SELECT client_id FROM raw.clients{SUFFIX})",
        ),
    }
    ddl(client, "")
    for table in TABLES:
        client.command(f"DROP TABLE IF EXISTS raw.{table}{SUFFIX}")
    ddl(client, SUFFIX)

    counts = {}
    for table, (columns, predicate) in extracts.items():
        destination = f"raw.{table}{SUFFIX}"
        schema = ", ".join(f"{row[0]} {row[1]}" for row in client.query(f"DESCRIBE TABLE {destination}").result_rows)
        client.command(
            f"INSERT INTO {destination} SELECT {columns} "
            f"FROM file('raw/{table}.csv.gz', 'CSVWithNames', '{schema}') WHERE {predicate}"
        )
        counts[table] = client.command(f"SELECT count() FROM {destination}")

    for table in TABLES:
        client.command(f"EXCHANGE TABLES raw.{table} AND raw.{table}{SUFFIX}")
        client.command(f"DROP TABLE raw.{table}{SUFFIX}")
    return counts


@dag(
    schedule=None,
    start_date=pendulum.datetime(2026, 11, 1, tz="Europe/Moscow"),
    catchup=False,
    max_active_runs=1,
    tags=["churnlens"],
    params={"first_day": Param("2026-11-21", type="string", format="date")},
)
def churnlens_daily_ingest():
    @task
    def plan_day():
        context = get_current_context()
        client = ch()
        client.command("CREATE DATABASE IF NOT EXISTS ingest")
        client.command(
            f"CREATE TABLE IF NOT EXISTS {STATE} (run_id String, data_through Date) "
            "ENGINE = MergeTree ORDER BY (data_through, run_id)"
        )
        previous = client.query(f"SELECT maxOrNull(data_through) FROM {STATE}").first_row[0]
        current = client.query(
            f"SELECT maxOrNull(data_through) FROM {STATE} WHERE run_id = %(run_id)s",
            parameters={"run_id": context["run_id"]},
        ).first_row[0]
        planned = current or (previous + DAY if previous else date.fromisoformat(context["params"]["first_day"]))
        config = json.loads(META.read_text(encoding="utf-8"))["config"]
        start = date.fromisoformat(config["start"])
        months = start.month - 1 + config["n_months"]
        end_exclusive = date(start.year + months // 12, months % 12 + 1, 1)
        if planned >= end_exclusive:
            raise ValueError(f"Архив закончился {end_exclusive - DAY}. Данных на {planned} нет.")
        if planned < start:
            raise ValueError(f"День {planned} вне архива генератора [{start}, {end_exclusive})")
        print(f"Дата загрузки: {planned}")
        return planned.isoformat()

    @task
    def load_day(day):
        planned = date.fromisoformat(day)
        client = ch()
        last = client.query(f"SELECT data_through, run_id FROM {STATE} ORDER BY data_through DESC LIMIT 1").result_rows
        if last:
            previous, run_id = last[0]
            if previous > planned or (previous == planned and run_id != get_current_context()["run_id"]):
                raise ValueError(f"День {planned} уже пройден, текущая дата {previous}")
        print(f"Строк после загрузки по {day}: {publish_raw(client, planned)}")

    @task
    def commit_day(day):
        context = get_current_context()
        client = ch()
        client.command(
            f"INSERT INTO {STATE} SELECT %(run_id)s, toDate(%(day)s) "
            f"WHERE NOT EXISTS (SELECT 1 FROM {STATE} WHERE run_id = %(run_id)s)",
            parameters={"run_id": context["run_id"], "day": day},
        )

    day = plan_day()
    build = dbt_build(["build", "--vars", '{"data_through": "{{ ti.xcom_pull(task_ids=\'plan_day\') }}"}'])
    load_day(day) >> build >> commit_day(day)


churnlens_daily_ingest()
