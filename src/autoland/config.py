"""Configuración central: variables de entorno (.env) + política determinista (configs/policy.yaml)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]

try:  # .env es opcional
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except Exception:  # pragma: no cover
    pass


def env(key: str, default: str = "") -> str:
    return os.getenv(key, default)


def env_bool(key: str, default: bool = False) -> bool:
    return env(key, str(default)).strip().lower() in {"1", "true", "yes", "si", "sí"}


def path(key: str, default: str) -> Path:
    p = Path(env(key, default))
    return p if p.is_absolute() else ROOT / p


class Settings:
    """Lectura perezosa: los tests pueden cambiar os.environ antes de usar settings."""

    @property
    def llm_backend(self) -> str:
        return env("LLM_BACKEND", "hf").lower()

    @property
    def decision_backend(self) -> str:
        return env("DECISION_BACKEND", "auto").lower()

    @property
    def rag_backend(self) -> str:
        return env("RAG_BACKEND", "chroma").lower()

    @property
    def crm_backend(self) -> str:
        return env("CRM_BACKEND", "sqlite").lower()

    @property
    def runtime_dir(self) -> Path:
        p = path("RUNTIME_DIR", "data/runtime")
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def base_model_dir(self) -> Path:
        return path("BASE_MODEL_DIR", "models/base/Llama-3.2-3B-Instruct")

    @property
    def adapter_dir(self) -> Path:
        return path("ADAPTER_DIR", "models/adapters/autoland-qlora")

    @property
    def merged_model_dir(self) -> Path:
        return path("MERGED_MODEL_DIR", "models/merged/autoland-llama32-3b")

    @property
    def heads_dir(self) -> Path:
        return ROOT / "models" / "heads"

    @property
    def retry_wait_seconds(self) -> float:
        return float(env("RETRY_WAIT_SECONDS", "0.2"))


settings = Settings()


@lru_cache(maxsize=1)
def _politica_base() -> dict:
    with open(ROOT / "configs" / "policy.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=16)
def _politica(tid: str) -> dict:
    from autoland.tenant import politica_de

    return politica_de(_politica_base(), tid)


def policy() -> dict:
    """Política de la concesionaria actual: configs/policy.yaml ⊕ configs/tenants/<id>.yaml (TEN-02)."""
    from autoland.tenant import actual

    return _politica(actual())


def _limpiar_politica() -> None:
    _politica_base.cache_clear()
    _politica.cache_clear()


policy.cache_clear = _limpiar_politica  # compatibilidad: config.policy.cache_clear()
