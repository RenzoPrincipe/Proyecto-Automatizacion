"""Descarga Llama 3.2 3B Instruct DIRECTAMENTE desde Hugging Face a models/base/.

Requisitos (una sola vez):
  1. Crea una cuenta en https://huggingface.co y acepta la licencia en
     https://huggingface.co/meta-llama/Llama-3.2-3B-Instruct  (modelo con acceso restringido)
  2. Crea un token de lectura (Settings > Access Tokens) y ponlo en .env como HF_TOKEN=hf_...
     (o ejecuta:  huggingface-cli login)

Uso:  python scripts/download_model.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from autoland.config import env, settings  # noqa: E402


def main() -> None:
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import GatedRepoError

    repo = env("HF_MODEL_ID", "meta-llama/Llama-3.2-3B-Instruct")
    destino = settings.base_model_dir
    token = env("HF_TOKEN") or None
    print(f"Descargando {repo} -> {destino}  (~6.5 GB)")
    try:
        snapshot_download(
            repo_id=repo, local_dir=destino, token=token,
            allow_patterns=["*.json", "*.safetensors", "tokenizer*", "*.model", "LICENSE*", "USE_POLICY*"],
            ignore_patterns=["original/*"],  # pesos consolidados de Meta: no se necesitan con transformers
        )
    except GatedRepoError:
        raise SystemExit("Acceso denegado: acepta la licencia del modelo en Hugging Face y revisa HF_TOKEN en .env")
    print("Listo. Archivos:", ", ".join(sorted(p.name for p in destino.iterdir())))


if __name__ == "__main__":
    os.environ.setdefault("HF_HUB_ENABLE_HF_TRANSFER", "0")
    main()
