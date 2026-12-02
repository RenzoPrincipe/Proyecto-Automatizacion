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


def test_bf16_solo_con_soporte_nativo(monkeypatch):
    tq = _script()
    assert tq.usar_bf16((7, 5)) is False      # T4: fp16 (el bf16 emulado es muy lento)
    assert tq.usar_bf16((8, 0)) is True       # A100
    assert tq.usar_bf16((8, 9)) is True       # L4


def test_retoma_desde_el_ultimo_checkpoint(tmp_path):
    tq = _script()
    assert tq.ultimo_checkpoint(tmp_path) is None
    for n in (25, 100, 75):
        (tmp_path / f"checkpoint-{n}").mkdir()
    (tmp_path / "checkpoint-tmp").mkdir()
    assert tq.ultimo_checkpoint(tmp_path).endswith("checkpoint-100")


def test_entrenables_quedan_en_fp32():
    import torch

    capa = torch.nn.Linear(4, 4).to(torch.bfloat16)
    capa.bias.requires_grad_(False)                      # congelado: no se toca
    tq = _script()
    assert tq.entrenables_a_fp32(capa) == 1
    assert capa.weight.dtype == torch.float32 and capa.bias.dtype == torch.bfloat16
    assert tq.entrenables_a_fp32(capa) == 0              # idempotente
