# AGENTS.md — instrucciones para agentes de código (Codex y similares)

La guía completa del proyecto está en `CLAUDE.md` (mapa del código, comandos y convenciones); léela antes de
cambiar algo. Aplica a cualquier agente, no solo a Claude Code.

Resumen de lo esencial:
- Pruebas: `python -m pytest -q` (sin GPU; usan `LLM_BACKEND=mock`). Toda funcionalidad nueva lleva prueba.
- **No cambies los prompts** (`src/autoland/llm/prompts.py`) ni el formato de entrada de `scripts/generate_data.py`
  sin regenerar datos y reentrenar: el formato de entrenamiento e inferencia debe ser idéntico.
- Umbrales y permisos viven en `configs/policy.yaml`, nunca en prompts. El LLM propone; las reglas validan.
- No subas ni compartas `.env`, `models/` ni `data/runtime/`.
- Entrenamiento del modelo en una PC con GPU NVIDIA: sigue `docs/prompt_entrenamiento_gpu.md`.
