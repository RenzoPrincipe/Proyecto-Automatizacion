"""Cabezas calibradas locales (TF-IDF + regresión logística + calibración isotónica/sigmoide).

Se entrenan con scripts/train_heads.py sobre los mismos datos simulados del LLM y
se guardan en models/heads/<tipo>.joblib. Son rápidas, deterministas y su p es calibrada.
"""
from __future__ import annotations

from functools import lru_cache

from autoland.config import settings


@lru_cache(maxsize=None)
def _load(tipo: str):
    path = settings.heads_dir / f"{tipo}.joblib"
    if not path.exists():
        return None
    import joblib

    return joblib.load(path)


def predict(tipo: str, texto: str) -> dict[str, float] | None:
    model = _load(tipo)
    if model is None:
        return None
    proba = model.predict_proba([texto])[0]
    return {str(c): float(p) for c, p in zip(model.classes_, proba)}
