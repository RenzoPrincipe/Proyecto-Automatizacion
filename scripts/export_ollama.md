# Exportar AutolandLLM a Ollama (opcional)

Úsalo si prefieres servir el modelo con Ollama (`LLM_BACKEND=ollama`) en lugar de transformers.

```powershell
# 1. Fusionar el adaptador
python scripts/merge_adapter.py

# 2. Convertir a GGUF con llama.cpp
git clone https://github.com/ggml-org/llama.cpp ..\llama.cpp
pip install -r ..\llama.cpp\requirements.txt
python ..\llama.cpp\convert_hf_to_gguf.py models\merged\autoland-llama32-3b --outfile models\autoland-llama32-3b-q8.gguf --outtype q8_0

# 3. Registrar en Ollama (usa el Modelfile de esta carpeta)
ollama create autoland-llama32 -f scripts\Modelfile
ollama run autoland-llama32 "Tipo: acuse\nContexto: {\"tramite\": \"consulta de reserva\"}"
```

En `.env`: `LLM_BACKEND=ollama` y `OLLAMA_MODEL=autoland-llama32`.

> Con Ollama la capa de decisión usa las cabezas calibradas (la puntuación de opciones por log-probabilidad solo existe en el backend `hf`).
