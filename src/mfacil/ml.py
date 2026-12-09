"""Classificador de conversão (árvore de decisão), configuração fixa do enunciado."""
import pandas as pd
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier

from mfacil.io_utils import resolve_input, write_json

FEATURES = ["price", "price_ratio", "user_bucket"]  # sem event_type_idx: vazamento
LABEL = "converteu"


def compute_accuracy(df: pd.DataFrame) -> float:
    X, y = df[FEATURES], df[LABEL]
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.3, random_state=42, shuffle=True
    )
    clf = DecisionTreeClassifier(random_state=42).fit(X_tr, y_tr)
    return round(float(accuracy_score(y_te, clf.predict(X_te))), 4)


def run(inp: str, out: str) -> None:
    df = pd.read_parquet(resolve_input(inp, "features.parquet"))
    write_json(out, {"accuracy": compute_accuracy(df)})
