"""Entrena las CABEZAS CALIBRADAS locales de la capa de decisión (Sistema 1).

TF-IDF (palabras + caracteres, robusto a faltas de ortografía) -> regresión logística ->
calibración sigmoide (Platt) con validación cruzada. Reporta exactitud, Brier y ECE.
Guarda models/heads/<tipo>.joblib, que decide() usa automáticamente (DECISION_BACKEND=auto|head).

Uso:  python scripts/train_heads.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, make_pipeline

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from autoland.governance.calibracion import brier, ece  # noqa: E402

TIPOS = ["intencion", "confirmacion", "aprobacion_humana"]


def construir():
    feats = FeatureUnion([
        ("pal", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True, strip_accents="unicode")),
        ("car", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True, strip_accents="unicode")),
    ])
    clf = CalibratedClassifierCV(LogisticRegression(max_iter=2000, C=4.0), method="sigmoid", cv=5)
    return make_pipeline(feats, clf)


def main() -> None:
    out = ROOT / "models" / "heads"
    out.mkdir(parents=True, exist_ok=True)
    for tipo in TIPOS:
        path = ROOT / "data" / "sim" / f"heads_{tipo}.csv"
        if not path.exists():
            raise SystemExit("Primero genera los datos: python scripts/generate_data.py")
        df = pd.read_csv(path).dropna()
        xtr, xte, ytr, yte = train_test_split(df.texto, df.etiqueta, test_size=0.15, random_state=42, stratify=df.etiqueta)
        modelo = construir().fit(xtr, ytr)
        proba = modelo.predict_proba(xte)
        pred = modelo.classes_[proba.argmax(1)]
        conf = proba.max(1)
        acierto = (pred == yte.values).astype(float)
        print(f"{tipo:18s} exactitud={acierto.mean():.3f}  Brier={brier(conf, acierto):.3f}  ECE={ece(conf, acierto):.3f}  "
              f"(n_test={len(yte)}, clases={list(modelo.classes_)})")
        joblib.dump(modelo, out / f"{tipo}.joblib")
    print(f"Cabezas guardadas en {out}")


if __name__ == "__main__":
    main()
