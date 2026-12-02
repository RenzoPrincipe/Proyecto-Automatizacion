"""Fusiona el adaptador QLoRA con el modelo base -> models/merged/ (para Ollama, vLLM o AWS).

Uso:  python scripts/merge_adapter.py
Luego (opcional) exporta a GGUF para Ollama: ver scripts/export_ollama.md
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from autoland.config import settings  # noqa: E402


def main() -> None:
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if not (settings.adapter_dir / "adapter_config.json").exists():
        raise SystemExit("No hay adaptador. Ejecuta primero: python scripts/train_qlora.py")
    print("Cargando base en bf16 (CPU o GPU)…")
    base = AutoModelForCausalLM.from_pretrained(settings.base_model_dir, dtype=torch.bfloat16, device_map="auto")
    model = PeftModel.from_pretrained(base, settings.adapter_dir).merge_and_unload()
    settings.merged_model_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(settings.merged_model_dir, safe_serialization=True)
    AutoTokenizer.from_pretrained(settings.base_model_dir).save_pretrained(settings.merged_model_dir)
    print(f"Modelo fusionado en {settings.merged_model_dir}")


if __name__ == "__main__":
    main()
