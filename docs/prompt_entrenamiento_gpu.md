Necesito tu ayuda para entrenar y cargar un modelo en mi PC. Trabaja paso a paso, muéstrame la salida de cada comando importante y no avances a la siguiente fase si la anterior falla.

## Contexto
Esta carpeta es el proyecto "Autoland" (Python, LangChain/LangGraph). Lee primero `AGENTS.md`, `CLAUDE.md` (guía completa del proyecto, válida para cualquier agente) y las secciones 2–4 de `README.md`.
El objetivo es hacer un ajuste fino QLoRA de **Llama 3.2 3B Instruct** (Hugging Face) con `scripts/train_qlora.py`, que carga el modelo en 4 bits con bitsandbytes y necesita **una GPU NVIDIA con CUDA**. El resultado se le devuelve a un compañero que solo tiene CPU, por eso al final hay que exportar el modelo a GGUF.

## Reglas
- No modifiques el código de `src/`, los prompts (`src/autoland/llm/prompts.py`) ni `scripts/generate_data.py`: el formato de entrenamiento debe coincidir con el de inferencia. Lo único que puedes ajustar es `configs/training.yaml` si la VRAM no alcanza, y debes informarme qué cambiaste.
- No actualices drivers de NVIDIA ni instales software del sistema sin preguntarme antes.
- Pregúntame antes de descargas grandes (el modelo pesa ~6.5 GB).
- Si algo falla, diagnostica la causa y propón la solución; no la ocultes ni la saltes.
- **Comandos largos** (descarga del modelo, entrenamiento completo, fusión y conversión a GGUF): no los ejecutes tú
  si pueden superar tu límite de tiempo por comando. Dame el comando exacto para que lo corra en mi propia terminal,
  con la salida guardada en un log (por ejemplo `python scripts/train_qlora.py 2>&1 | Tee-Object -FilePath train.log`),
  y cuando te avise, lee el log y continúa. Los comandos cortos (verificaciones, pruebas, la prueba de 30 pasos) sí
  puedes ejecutarlos tú.
- Si tu entorno bloquea la red o pide aprobación para instalar paquetes o descargar, avísame qué debo aprobar.

## Fase 1 · Verificar si la GPU sirve (antes de instalar nada pesado)
1. Ejecuta `nvidia-smi` y anota: modelo de GPU, VRAM total, versión del driver y la "CUDA Version" que soporta.
2. Anota la RAM total, el espacio libre en el disco del proyecto (hacen falta ~25 GB) y la versión de Python disponible (debe ser 3.11 o 3.12).
3. Dame un veredicto con este criterio:
   - **VRAM ≥ 8 GB**: apta con la configuración por defecto.
   - **VRAM de 6 a 8 GB**: probablemente apta bajando `batch_size` a 1–2 y subiendo `grad_accum` para mantener batch_size × grad_accum = 16.
   - **VRAM < 6 GB, GPU que no es NVIDIA o sin driver CUDA**: no apta. Detente y explícame por qué.
4. Detente y espera mi confirmación antes de seguir.

## Fase 2 · Entorno
1. Crea un entorno virtual nuevo en la carpeta del proyecto: `py -3.12 -m venv .venv` (o 3.11) y actívalo.
2. Instala PyTorch con CUDA según la "CUDA Version" de `nvidia-smi` (índices cu121 / cu124 / cu126 / cu128 en https://download.pytorch.org/whl/; una RTX serie 50 necesita cu128 y un torch reciente).
3. `pip install -r requirements.txt`, `pip install -r requirements-train.txt` y `pip install -e .`
4. Verifica todo con pruebas reales:
   - `python -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0), torch.cuda.get_device_capability(0), torch.cuda.is_bf16_supported())"`
   - Una prueba mínima de bitsandbytes en 4 bits sobre la GPU (por ejemplo, una capa `bnb.nn.Linear4bit` en `cuda` con un forward). Si falla, la GPU no sirve para QLoRA aunque tenga CUDA: detente y explícame.
5. `copy .env.example .env`. En `.env` deja `LLM_BACKEND=hf` y `RAG_BACKEND=keyword`. Pídeme mi `HF_TOKEN`. Antes debo aceptar la licencia del modelo en https://huggingface.co/meta-llama/Llama-3.2-3B-Instruct; si la descarga da error de acceso, es porque falta aprobarla.
6. Corre `python -m pytest -q`. Deben pasar todas las pruebas: usan un modelo simulado y verifican que el proyecto quedó bien instalado.

## Fase 3 · Modelo y datos
```
python scripts/seed_data.py
python scripts/download_model.py
python scripts/generate_data.py
python scripts/train_heads.py
```
Confirma que exista `models/base/Llama-3.2-3B-Instruct/config.json` y que `data/sim/train.jsonl` y `data/sim/eval.jsonl` tengan ejemplos.

## Fase 4 · Entrenamiento
1. Prueba corta: `python scripts/train_qlora.py --max-steps 30`. Vigila la VRAM con `nvidia-smi`. Si hay "CUDA out of memory", ajusta `configs/training.yaml` (primero `batch_size`, compensando con `grad_accum`; solo si no basta, `max_seq_len`, después de medir la longitud real en tokens de los ejemplos para no cortar ninguno) y repite.
2. Entrenamiento completo: `python scripts/train_qlora.py`. Anota la duración, la pérdida (loss) de entrenamiento y la de evaluación.
3. Confirma que exista `models/adapters/autoland-qlora/adapter_config.json`.

## Fase 5 · Evaluar
```
python scripts/eval_model.py --reglas
python scripts/eval_model.py
python scripts/eval_langsmith.py --local --limit 60
```
Compara el modelo entrenado contra la línea base de reglas por tarea (intención, extracción, alternativa, entidad, mensajes) y dime en qué mejora y en qué no.

## Fase 6 · Cargar el modelo y probarlo en el chat
1. Con `LLM_BACKEND=hf` ejecuta, por ejemplo:
   `python -c "from autoland.chat import responder; import json; print(json.dumps(responder('gpu-1', 'Hola, quiero reservar un Tucson en Trujillo con 3% de descuento por whatsapp'), ensure_ascii=False, indent=1))"`
   y luego `responder('gpu-1', 'sí, confirmo')`. Verifica que el log diga que cargó el adaptador QLoRA y muéstrame las respuestas.
2. Levanta el chat (`uvicorn autoland.api.main:app --port 8000`), abre http://localhost:8000 y prueba el guion de demostración de la sección 6 del README (reserva, crédito y el mensaje con ambas intenciones del supervisor híbrido). Anota si con el modelo real el supervisor sigue armando el plan «reserva → crédito» (en los logs o con `/trazas`: evento `plan_multi_intencion`).

## Fase 7 · Exportar para un PC sin GPU (GGUF Q4_K_M)
1. `python scripts/merge_adapter.py` → `models/merged/autoland-llama32-3b/`
2. Convierte con llama.cpp (consulta `scripts/export_ollama.md`):
   - `python <llama.cpp>/convert_hf_to_gguf.py models/merged/autoland-llama32-3b --outfile models/autoland-llama32-3b-f16.gguf --outtype f16`
   - Cuantiza a Q4_K_M con `llama-quantize` (binarios precompilados en las releases de llama.cpp en GitHub): `llama-quantize models/autoland-llama32-3b-f16.gguf models/autoland-llama32-3b-q4_k_m.gguf Q4_K_M`
3. Si tengo Ollama instalado, verifica el GGUF: crea un Modelfile temporal con `FROM` apuntando al archivo q4_k_m (copia el TEMPLATE y los PARAMETER de `scripts/Modelfile`), ejecuta `ollama create autoland-llama32 -f <Modelfile>` y luego `ollama run autoland-llama32` con un mensaje de prueba.

## Fase 8 · Entrega
Crea una carpeta `entrega_autoland/` con:
- `models/adapters/autoland-qlora/` (adaptador)
- `models/heads/` (cabezas calibradas)
- `models/autoland-llama32-3b-q4_k_m.gguf`
- `data/sim/eval_modelo.json` y `data/sim/eval_reglas.json`
- `configs/training.yaml` si lo modificaste
- `REPORTE_ENTRENAMIENTO.md` con: GPU, VRAM, driver, versiones (Python, torch, CUDA, transformers, peft, trl, bitsandbytes), cambios en la configuración y por qué, duración, pérdidas, métricas comparadas con la línea base, el resultado de la prueba del chat y cualquier problema encontrado.

No incluyas `.env`, `.venv`, `models/base/`, `models/merged/` ni el GGUF f16 (pesan mucho o contienen mi token).
