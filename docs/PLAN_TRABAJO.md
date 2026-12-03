# PLAN DE TRABAJO — Autoland

> Bitácora viva del trabajo. **Léela al empezar cada sesión** y actualízala al terminar cada tarea
> (estado, decisiones y siguiente paso). Contexto completo del proyecto: `CONTEXTO_PROYECTO.md`; convenciones: `CLAUDE.md`.

Repositorio: https://github.com/RenzoPrincipe/Proyecto-Automatizacion (público — no subir `.env`, `models/`, `data/runtime/`).

## Cómo usar este archivo
- Estados: `[ ]` pendiente · `[~]` en curso · `[x]` hecho · `[-]` descartado (con motivo).
- Cada tarea terminada: marcarla, anotar la fecha y, si aplica, el commit.
- Las decisiones van en la sección **Decisiones** con fecha y motivo (no se re-discuten sin un motivo nuevo).
- Antes de cerrar una sesión: llenar **Próximo paso**.

## Próximo paso
- **Revisión humana de la Iteración 1** (`docs/sdd/`): constitución, organización, spec, plan y tareas; anotar la
  aprobación en `docs/sdd/README.md`. Definir las otras 2 concesionarias de la demo.
- Luego, Iteración 2 según `docs/plan_cambio_enfoque.md`, empezando por multi-concesionaria (tenant) en el código.

## En curso
- (nada en curso)

## Pendientes conocidos (backlog)
- [ ] Evaluar GGUF Q4_K_M (≈1.5–2× más rápido en CPU) contra Q8_0 con `eval_model.py` antes de adoptarlo.
- [ ] Respuestas en streaming token a token en el chat (menor espera percibida).
- [ ] Mejorar la elección de alternativa del LLM (69 % en simulados): más ejemplos o dejarla solo a las reglas.
- [ ] Evaluar con 50–100 mensajes reales escritos a mano (los datos simulados dan métricas optimistas).
- [ ] Corregir el README: dice 52 pruebas (son 62) y el ejemplo de instalación usa una ruta de otra PC.
- [ ] Limpiar los ~100 avisos de `ruff check` (no bloquean).
- [ ] Entregables del curso en `docs/*.docx` (4 capas con elementos LCEL, grafo, LangSmith, Deep Agents).
- [ ] Despliegue en AWS (plan en `infra/aws/README.md`).

## Hecho
- [x] 2026-12-03 · Iteración 2 (T2-01…14): 3 concesionarias aisladas (una base por concesionaria), backoffice con sesiones y
  bandeja HITL, portal del cliente, Deep Agents documentados con 4 frenos, prompt de 12 bloques medido (se mantiene v1),
  despliegue documentado (componentes, AWS, aislamiento, plantillas AgentCore), costos (TCO, ROI, VAN) con tokens
  medidos, constitución v2 aprobada y guion de demo. 296 pruebas; batería real 97/97. Pendiente: ajustar conclusiones.
- [x] 2026-12-02 · Iteración 1 aprobada por el equipo (Arhuis, Rodríguez, Príncipe, Vásquez) con el art. 7.2 vigente
  desde la iteración 1: correo SMTP, servicio de entidades con portal del evaluador y webhook, documentos reales (PDF)
  y planificador de plazos con la hora real + buzón en el chat (INT-01…06, T1-19…24). 229 pruebas; verificado en el
  navegador de punta a punta. Pendiente del equipo: contraseña de aplicación SMTP en `.env` y (opcional) Tesseract.
- [x] 2026-12-02 · Defensa en profundidad del chat (T1-18, ROB-07…10): reglas + juez de propósitos + capa suave +
  moderación de salida + red team con holdouts + `/rechazos`. Escape: 41.7 % (solo reglas) → 0 % en el catálogo y 13.3 %
  en frases nuevas, sin daño (validación §5). Llama Guard 1B/8B descartados. `OLLAMA_BASE_URL` a 127.0.0.1 (−2 s).
- [x] 2026-12-02 · Límites del chat (CHAT-07/08, T1-17): «recomiéndame un auto para robar un banco» abría AG-02.
  Pedidos ilícitos se rechazan en la red de seguridad (`robustez.ilicito`, traza `pedido_rechazado`); consejos e
  hipótesis van al asistente; AG-02 exige vocabulario de crédito. 180 pruebas; modelo real 37/37 (seguridad + consulta).
- [x] 2026-12-02 · `puntos y apuntes.txt` borrado de todo el historial de GitHub (filter-branch + push forzado) e ignorado.
- [x] 2026-12-02 · Iteración 1 en SDD (`docs/sdd/`): README del marco, organización escalada, constitución v1,
  spec (CHAT, RES, CRE, ROB, DA, NF), plan, tareas y validación con trazabilidad. La validación halló 3 huecos de
  pruebas (falla del orquestador AG-01/AG-02 y de extracción): agregadas. `AGENTS.md` con el flujo SDD. 152 pruebas.
- [x] 2026-12-02 · Robustez en 4 capas: (1) red de seguridad del chat (`robustez.py`: asesor, empezar de nuevo, cancelar,
  ayuda; esperas del personal; detector de bucles; sin respuestas vacías; entrada saneada); (2) batería de 58
  conversaciones con invariantes (`governance/conversaciones.py`, `tests/test_robustez.py`, `scripts/robustez.py` con el
  LLM real); (3) simulador de clientes con deformaciones y regresiones permanentes (`scripts/simular_clientes.py`,
  `tests/casos_regresion.json`; 800/800 sin fallas en mock); (4) intención «consulta» en la cabeza calibrada (los datos
  del LLM no cambian) y salud conversacional con alertas (`reporting.salud_conversacional`, `/salud`, `scripts/salud.py`).
- [x] 2026-12-02 · Esperas de datos con salida (`graphs/desvio.py`): si el cliente pregunta otra cosa la responde el
  asistente y el trámite queda en pausa; «cancelar» lo cierra. AG-01 lista los modelos disponibles en la sede cuando
  falta el modelo. Caso real: «¿qué autos tienen en Trujillo?» quedaba atrapado pidiendo el modelo. 77 pruebas.
- [x] 2026-12-02 · Ollama en la Vega 8 integrada (Vulkan; `OLLAMA_VULKAN=1`, `OLLAMA_IGPU_ENABLE=1` como variables de
  usuario). Lectura del prompt ~3–4× más rápida (760 tok: 24 s → 6 s); «¿atienden los domingos?» 12.7 s → ~5–9 s.
  Evaluación 440 ejemplos: igual que en Colab (intención, extracción, entidad y mensajes ≈100 %; alternativa 72 %).
- [x] 2026-12-02 · Latencia: Ollama mantiene el modelo en memoria (`OLLAMA_KEEP_ALIVE=-1`) y la API lo precarga al
  arrancar; se quitan los 20–30 s de recarga tras 5 min sin uso. Medido en CPU: lectura del prompt ~21–34 tok/s,
  escritura ~7.5 tok/s. Se descartó acortar el contexto (decisión del usuario: no perder contexto); Q4 queda en backlog.
- [x] 2026-12-02 · Consultas generales con respuesta libre del LLM: las reglas eligen las herramientas de lectura
  según lo que menciona el cliente, el LLM redacta con sus palabras (`prompts.ASISTENTE`) y un guardián valida cifras y
  modelos. El ciclo de tool calling del LLM queda opcional (`consultor.tool_calling_llm`): con el modelo de 3B pedía
  herramientas sin motivo («hola» → Corolla en Lima). 71 pruebas en verde.
- [x] 2026-12-02 · **LISTO para producción** en la PC: Ollama 0.40.19 instalado, GGUF en `models/`, modelo
  `autoland-llama32` registrado, `.env` con `LLM_BACKEND=ollama`. `verificar_produccion.py` → LISTO (LLM, decisión,
  RAG, checkpointer, CRM). Reserva de punta a punta por el chat con el modelo real: 78 s el primer mensaje (carga del
  modelo), 13 s la confirmación. 67 pruebas en verde.
- [x] 2026-12-02 · GGUF q8_0 exportado: `MyDrive/autoland/autoland-llama32-3b-q8.gguf` (3.2 GB). La fusión se hizo en un
  entorno CPU de Colab (sin cuota de GPU); la celda 10 se corrigió (torchao y torch de llama.cpp, commit f7a596f).
- [x] 2026-12-02 · Evaluación por tarea (440 ejemplos, `MyDrive/autoland/eval.log`): intención 100 %, extracción
  consulta 98.8 % exacta, solicitud y documento 100 %, entidad 100 %, mensajes 100 % (hechos y texto limpio),
  **alternativa 69.4 %** (la elección final la valida el puntaje determinista del agente).
- [x] 2026-12-02 · Entrenamiento completo QLoRA en Colab (T4, fp16, 404 pasos, 2 épocas, 67 min). train_loss 0.033,
  eval_loss 0.0083, exactitud por token 99.6 % (simulados). Adaptador en `MyDrive/autoland/autoland-qlora/` y
  `autoland-qlora.zip` (89 MB); log en `MyDrive/autoland/train.log`.
- [x] 2026-12-02 · Acceso a Llama 3.2 aprobado (ACCEPTED); token `autoland-colab` en Secretos de Colab.
- [x] 2026-12-02 · `train_qlora.py` compatible con la T4: camino fp32 de TRL (commit d7ddf6b), fp16 nativo en vez de bf16
  emulado + checkpoints/reanudación (f6866c8), LoRA en fp32 para el GradScaler (d9a2fa4). De ~48 s a ~9 s por paso.
- [x] 2026-12-02 · Repo subido a GitHub (`main`), sin `docs/*.docx`, `docs/*.pdf` ni `SESIONES/` (también quitados del historial; siguen en local).
- [x] 2026-12-02 · Dependencias instaladas en `.venv` (torch 2.15 CPU, transformers 5.25, peft 0.22, chroma, sentence-transformers).
- [x] 2026-12-02 · Cabezas calibradas entrenadas (`models/heads/`) e índice Chroma construido (55 fragmentos).
- [x] 2026-12-02 · Modo producción: `src/autoland/produccion.py`, `scripts/verificar_produccion.py`, `/health` con componentes, `AUTOLAND_ENTORNO`.
- [x] 2026-12-02 · Cuaderno `notebooks/entrenar_colab.ipynb` (QLoRA en T4 → adaptador + GGUF a Drive).
- [x] 2026-12-02 · Pruebas herméticas (`conftest.py` fija DECISION_BACKEND=reglas y desarrollo) + `tests/test_produccion.py`.
- [x] 2026-12-01 · `CONTEXTO_PROYECTO.md` (contexto completo para otra IA).
- [x] 2026-12-01 · `CLAUDE.md` mejorado (comandos de una prueba, flujo de un mensaje, estado del entorno).
- [x] 2026-12-01 · Repositorio git inicializado y conectado a GitHub; `.gitignore` ampliado.
- [x] Antes de 2026-12-01 · AG-01, AG-02, supervisor híbrido, Deep Agent, LCEL, RAG, MCP, gobierno, API; 57 pruebas en verde.

## Decisiones
- 2026-12-02 · Cambio de enfoque: Autoland pasa a ser una plataforma para varias concesionarias (3 en la demo), con marco
  SDD; mensajería real por correo (SMTP); entidades financieras como servicio local con portal de evaluador; el archivo
  de notas del profesor se borra del historial del repositorio. Detalle en `docs/plan_cambio_enfoque.md`.
- 2026-12-02 · «Robusto» = nunca atrapado, nunca inventa, siempre hay salida (asesor) y los fallos se detectan con
  pruebas/simulación antes que el usuario. La intención «consulta» solo vive en la cabeza calibrada y las reglas; el LLM
  sigue con reserva/credito/otro (no se reentrena).
- 2026-12-02 · Para bajar la latencia no se recorta el contexto ni se cuantiza más (pedido del usuario: sin perder
  contexto ni calidad); se usa la GPU integrada y la caché de prefijo de Ollama.
- 2026-12-02 · En consultas generales el LLM conversa libre, pero los datos (precios, stock, políticas) los traen
  herramientas elegidas por reglas y un guardián valida la respuesta; las reservas y créditos siguen el flujo BPMN.
- 2026-12-02 · El material del curso (`docs/*.docx`, `docs/*.pdf`, `SESIONES/`) no se versiona: tiene datos del grupo y material del docente.
- 2026-12-02 · En GPU con capacidad < 8.0 (T4) se entrena en fp16; `torch.cuda.is_bf16_supported()` no sirve para decidirlo (cuenta el bf16 emulado).
- 2026-12-02 · Entrenar en Google Colab (la PC no tiene GPU NVIDIA) y servir el modelo en CPU como GGUF con Ollama
  (transformers en CPU float32 es demasiado lento para un Ryzen 3).
- 2026-12-02 · "Listo para producción" = `AUTOLAND_ENTORNO=produccion` bloquea el arranque si un componente usa respaldo;
  los respaldos por llamada (with_fallbacks/reglas/plantillas) se mantienen por la convención 3.
- 2026-12-01 · Se trabaja con `LLM_BACKEND=mock` en esta PC hasta tener el modelo entrenado (desde 2026-12-02 el RAG ya usa Chroma).
- 2026-12-01 · Un solo Deep Agent (analista virtual, `/investigar`); AG-01/AG-02 siguen el BPMN de forma determinista.
- 2026-12-01 · Seguimiento del trabajo en este archivo + memoria de Claude + un commit por tarea.

## Estado de las pruebas
- Última corrida: 2026-12-03 · 296 passed (`.\.venv\Scripts\python.exe -m pytest -q`).
