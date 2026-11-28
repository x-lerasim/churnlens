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


from sklearn.metrics import average_precision_score

x_test = test.loc[:, feature_columns].copy()
y_test = test["target"].astype(int)

for column in categorical_features:
    x_test[column] = x_test[column].astype("string").fillna("unknown")

churn_probability = model.predict_proba(x_test)[:, 1]

print(f"Клиентов в сентябре: {len(y_test)}")
print(f"Доля ушедших в следующие два месяца: {y_test.mean():.2%}")
print(f"Average Precision: {average_precision_score(y_test, churn_probability):.4f}")

risk_scores = test[["client_id", "target"]].copy()
risk_scores["churn_probability"] = churn_probability

top_count = round(len(risk_scores) * 0.10)
top_risk = risk_scores.nlargest(top_count, "churn_probability")
caught = int(top_risk["target"].sum())
total_churned = int(y_test.sum())

print(f"Клиентов в группе риска: {len(top_risk)}")
print(f"Из них ушли: {caught} из {total_churned}")
print(f"Доля ушедших внутри группы: {caught / len(top_risk):.1%}")
print(f"Доля всех ушедших, попавших в группу: {caught / total_churned:.1%}")

model.save_model("/ml/churn_model.cbm")

from sklearn.metrics import precision_recall_curve

val_scores = model.predict_proba(x_val)[:, 1]
precision, recall, thresholds = precision_recall_curve(y_val, val_scores)

# Среди порогов с охватом от 80% выбираем самый точный на июле.
eligible = [i for i in range(len(thresholds)) if recall[i] >= 0.80]
best = max(eligible, key=lambda i: (precision[i], recall[i]))
threshold = thresholds[best]

print(f"\nПорог риска по июлю: {threshold:.4f}")
print(f"Июль: точность {precision[best]:.1%}, полнота {recall[best]:.1%}")

# На сентябре применяем тот же порог.
flagged = churn_probability >= threshold
selected = int(flagged.sum())
caught = int(y_test[flagged].sum())
total_churned = int(y_test.sum())

print(f"Сентябрь: в списке риска {selected} из {len(y_test)} клиентов")
print(f"Поймали {caught} из {total_churned} уходов")
if selected:
    print(f"Точность: {caught / selected:.1%}")
print(f"Полнота: {caught / total_churned:.1%}")
