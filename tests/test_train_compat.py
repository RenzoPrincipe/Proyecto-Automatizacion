"""Compatibilidad del entrenamiento QLoRA con GPU de capacidad < 8.0 (T4 de Colab), sin GPU ni TRL instalados."""
import importlib.util
import sys
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location("train_qlora", RAIZ / "scripts" / "train_qlora.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_t4_desactiva_addmm_con_salida_fp32(monkeypatch):
    falsos = {}
    for nombre in ("trl", "trl.kernels", "trl.kernels.chunked_logprob", "trl.kernels.chunked_divergence"):
        falsos[nombre] = types.ModuleType(nombre)
        monkeypatch.setitem(sys.modules, nombre, falsos[nombre])
    falsos["trl.kernels.chunked_logprob"]._MM_OUT_DTYPE = True
    falsos["trl.kernels.chunked_divergence"]._MM_OUT_DTYPE = True

    tq = _script()
    assert tq.compat_gpu_antigua((8, 6)) is False                       # A100/L4/RTX 30+: sin cambios
    assert falsos["trl.kernels.chunked_logprob"]._MM_OUT_DTYPE is True
    assert tq.compat_gpu_antigua((7, 5)) is True                        # T4
    assert falsos["trl.kernels.chunked_logprob"]._MM_OUT_DTYPE is False
    assert falsos["trl.kernels.chunked_divergence"]._MM_OUT_DTYPE is False


def test_sin_trl_no_falla(monkeypatch):
    monkeypatch.setitem(sys.modules, "trl.kernels.chunked_logprob", None)   # import -> ImportError
    monkeypatch.setitem(sys.modules, "trl.kernels.chunked_divergence", None)
    assert _script().compat_gpu_antigua((7, 5)) is True
