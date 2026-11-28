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


feature_columns = labeled.columns.drop(["client_id", "snapshot_date", "target"])
categorical_features = ["hotel_type", "region", "tariff"]

x_train = train.loc[:, feature_columns].copy()
y_train = train["target"].astype(int)

x_val = val.loc[:, feature_columns].copy()
y_val = val["target"].astype(int)

for features in (x_train, x_val):
    for column in categorical_features:
        features[column] = features[column].astype("string").fillna("unknown")


model = catboost.CatBoostClassifier(
    iterations = 200,
    cat_features = categorical_features,
    random_seed = 42,
)

model.fit(x_train, y_train, eval_set=(x_val, y_val))

