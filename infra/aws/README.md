# Camino a AWS (futuro)

El código ya está separado por capas intercambiables por variable de entorno; desplegar en AWS es cambiar
implementaciones, no reescribir agentes.

| Capa (diagrama) | Local (hoy) | AWS (futuro) | Qué cambia |
|---|---|---|---|
| Portal + API REST | `uvicorn` en tu PC | ECS Fargate o App Runner detrás de ALB (`infra/Dockerfile`) | nada en el código |
| Capa cognitiva (AutolandLLM) | `LLM_BACKEND=hf` (transformers + QLoRA) | SageMaker endpoint o EC2 g5/g6 con vLLM (`LLM_BACKEND=endpoint`) | `merge_adapter.py` y subir `models/merged` a S3 |
| Capa de decisión | cabezas `models/heads/*.joblib` | mismas, dentro de la imagen | nada |
| Conocimiento (RAG) | Chroma en `data/runtime/chroma` | RDS PostgreSQL + pgvector (`langchain-postgres`) | `knowledge.get_vectorstore()` |
| CRM | SQLite (+ vista en Google Sheets) | RDS/Aurora o DynamoDB | `tools/crm.py` (misma interfaz) |
| Checkpointer LangGraph | `SqliteSaver` | `PostgresSaver` (`langgraph-checkpoint-postgres`) | `graphs/supervisor.grafo()` |
| Documentos del cliente | `data/sample_docs` (OCR simulado) | S3 + Amazon Textract | `tools/documentos.leer()` |
| Mensajería | chat local | WhatsApp Business API / Amazon SES | `tools/mensajeria._transport()` |
| Temporizadores (12 h, 24 h, 3 d, 10 d) | reloj simulado `/avanzar` | EventBridge Scheduler que reanuda el hilo (`Command(resume=...)`) | un Lambda que llama a `/api/chat` interno |
| Gobierno | `trazas.sqlite` + LangSmith opcional | LangSmith + CloudWatch; secretos en Secrets Manager | variables de entorno |
| Datos personales (Ley 29733) | `knowledge/pii.py` | + cifrado KMS en S3/RDS | configuración |

Orden sugerido: 1) imagen de la app en ECR con `LLM_BACKEND=mock`; 2) endpoint del modelo; 3) Postgres
(checkpointer + pgvector + CRM); 4) EventBridge para los temporizadores reales.
