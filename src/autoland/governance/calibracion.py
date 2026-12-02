"""Métricas del BUCLE DE CALIBRACIÓN: Brier, ECE y sugerencia de umbrales tau por tipo de decisión."""
from __future__ import annotations

import numpy as np


def brier(conf, acierto) -> float:
    conf, acierto = np.asarray(conf, float), np.asarray(acierto, float)
    return float(np.mean((conf - acierto) ** 2)) if len(conf) else float("nan")


def ece(conf, acierto, bins: int = 10) -> float:
    """Expected Calibration Error: |confianza media - exactitud| ponderado por bin."""
    conf, acierto = np.asarray(conf, float), np.asarray(acierto, float)
    if not len(conf):
        return float("nan")
    edges = np.linspace(0, 1, bins + 1)
    total = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (conf > lo) & (conf <= hi)
        if m.any():
            total += m.mean() * abs(conf[m].mean() - acierto[m].mean())
    return float(total)


def sugerir_tau(conf, acierto, precision_objetivo: float = 0.95, minimo: int = 20) -> float | None:
    """Menor umbral p tal que las decisiones con p >= umbral aciertan al menos `precision_objetivo`."""
    conf, acierto = np.asarray(conf, float), np.asarray(acierto, float)
    for t in np.round(np.arange(0.5, 1.0, 0.01), 2):
        m = conf >= t
        if m.sum() >= minimo and acierto[m].mean() >= precision_objetivo:
            return float(t)
    return None
