import os
import pandas as pd
import catboost
import clickhouse_connect

client = clickhouse_connect.get_client(
    host = os.environ['CLICKHOUSE_HOST'],
    port = os.environ['CLICKHOUSE_PORT'],
    user = os.environ['CLICKHOUSE_USER'],
    password = os.environ['CLICKHOUSE_PASSWORD'],

)


df = client.query_df('SELECT * FROM marts.ml_client_snapshot')


labeled = df.dropna(subset=["target"]).copy()
labeled["snapshot_date"] = pd.to_datetime(labeled["snapshot_date"])

train = labeled.loc[labeled["snapshot_date"] <= "2026-05-01"]
val = labeled.loc[labeled["snapshot_date"] == "2026-07-01"]
test = labeled.loc[labeled["snapshot_date"] == "2026-09-01"]

for name, sample in [("train", train), ("val", val), ("test", test)]:
    churned = sample.loc[sample["target"] == 1, "client_id"].nunique()
    print(f"{name}: {len(sample)} строк, {churned} уникальных ушедших")