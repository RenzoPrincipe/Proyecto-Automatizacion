# Despliegue de Autoland (DEP-01 … DEP-04) — documentado, no ejecutado

> Dos vistas que se leen juntas (S12): la **de componentes** (qué piezas hay y qué interfaz expone cada una,
> independiente del proveedor) y la **de arquitectura** (dónde corre cada pieza en AWS, con fronteras y servicios
> nombrados). Más el **aislamiento por concesionaria**. Diagramas generados con `python scripts/diagramas_despliegue.py`.

| Diagrama | Archivo |
|---|---|
| Vista de componentes | [componentes.svg](componentes.svg) |
| Vista de arquitectura AWS | [arquitectura_aws.svg](arquitectura_aws.svg) |
| Aislamiento por tenant | [aislamiento_tenant.svg](aislamiento_tenant.svg) |

## 1. Componentes e interfaces (DEP-01)

| Componente (unidad desplegable) | Interfaz provista | Requiere | Hoy en local |
|---|---|---|---|
| Portal web del cliente | HTTPS :443 (estático) | API REST | `/c/{id}` servido por la API |
| Backoffice del personal | HTTPS :443 (estático) | API REST con sesión | `/backoffice` |
| **API y orquestador de agentes** | REST :443 `/api/chat` (SSE), `/api/bo/*`, `/api/tramites`, `/api/documentos`, webhook `/api/entidades/respuesta` | modelo, datos, conocimiento, objetos, correo, entidades, eventos | FastAPI + LangGraph (`uvicorn`) |
| Servicio de modelo (AutolandLLM) | HTTP :11434 (Ollama) / OpenAI-compatible | — | Ollama en la Vega 8 |
| Planificador de plazos | eventos de vencimiento | API (reanudar) | hilo `planificador.py` |
| Datos transaccionales | SQL | — | SQLite por concesionaria |
| Conocimiento | búsqueda vectorial | — | Chroma (colección por concesionaria) |
| Documentos | objetos | — | `data/runtime/documentos/` |
| Correo saliente | SMTP :587 / API | — | Gmail SMTP |
| Observabilidad | trazas y métricas | — | `trazas_*.sqlite` (+ LangSmith opcional) |
| Servicio de entidades (externo) | REST :8100 `/api/expedientes` + portal del evaluador | webhook de Autoland | `servicio_entidades` |

## 2. Arquitectura en AWS (DEP-02)

| Componente | Servicio de AWS | Protocolo / frontera |
|---|---|---|
| Portal y backoffice | **Amazon CloudFront + S3** (OAC), **Route 53**, **AWS WAF** | HTTPS :443 desde Internet |
| Identidad | **Amazon Cognito** (un grupo por concesionaria; claim `tenant_id`) | OIDC/JWT |
| Entrada de la API | **Amazon API Gateway** (HTTP API) con autorizador Cognito → **AWS Lambda** proxy | REST :443 → SDK |
| API y orquestador | **Amazon Bedrock AgentCore Runtime** (contenedor ARM64 :8080 en **ECR**, `BedrockAgentCoreApp`) | VPC privada |
| Memoria de conversación | **AgentCore Memory** (corto plazo) o `PostgresSaver` en Aurora | SDK |
| Modelo | **Amazon SageMaker** endpoint (AutolandLLM con vLLM en `ml.g5.xlarge`); **Amazon Bedrock** (Claude) opcional para el Analista | HTTPS (PrivateLink) |
| Datos y conocimiento | **Aurora Serverless v2 (PostgreSQL)** con un esquema por concesionaria, **RLS** y **pgvector** | SQL :5432 en VPC |
| Documentos y OCR | **Amazon S3** (prefijo por concesionaria, SSE-KMS) + **Amazon Textract** | S3 API |
| Plazos | **Amazon EventBridge Scheduler** (un horario por espera) → Lambda → reanudar | eventos |
| Correo | **Amazon SES** | API |
| Secretos y cifrado | **AWS Secrets Manager**, **AWS KMS** | — |
| Observabilidad | **Amazon CloudWatch** (un log group por concesionaria; Transaction Search) + LangSmith opcional | — |
| Servicio de entidades (demo) | **Amazon ECS Fargate** + ALB (en producción: APIs reales de cada banco) | REST |

**Flujo:** CloudFront → API Gateway (Cognito) → Lambda → `invoke_agent_runtime` → AgentCore Runtime → modelo, datos y
servicios. **Plazos:** al quedar una espera con plazo, se crea un horario en EventBridge Scheduler que, al vencer, invoca
una Lambda que reanuda el hilo (lo que hoy hace `planificador.py`). **Webhook de la entidad:** API Gateway valida la
firma → Lambda → runtime.

## 3. Aislamiento por concesionaria (DEP-03)

| Capa | AWS | Local (hoy) |
|---|---|---|
| Identidad | Cognito: grupo y claim `tenant_id` | portal `/c/{id}` o sesión firmada |
| Permisos | IAM: la Lambda asume un rol con la etiqueta de sesión `tenant_id` (ABAC) | `contextvars` en `tenant.py` |
| Datos | Aurora: esquema por concesionaria + RLS sobre `tenant_id` | una base SQLite por concesionaria |
| Objetos | S3: prefijo `docs/{tenant_id}/` condicionado por la etiqueta | carpeta por conversación |
| Registros y costo | CloudWatch: log group por concesionaria | `trazas_{tenant}.sqlite` |

**Política IAM mínima del rol de sesión (ABAC, extracto):**
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject"],
     "Resource": "arn:aws:s3:::autoland-documentos/docs/${aws:PrincipalTag/tenant_id}/*"},
    {"Effect": "Allow", "Action": ["logs:CreateLogStream", "logs:PutLogEvents"],
     "Resource": "arn:aws:logs:*:*:log-group:/autoland/${aws:PrincipalTag/tenant_id}:*"},
    {"Effect": "Allow", "Action": ["rds-db:connect"],
     "Resource": "arn:aws:rds-db:*:*:dbuser:*/app_${aws:PrincipalTag/tenant_id}"},
    {"Effect": "Allow", "Action": ["sagemaker:InvokeEndpoint"], "Resource": "arn:aws:sagemaker:*:*:endpoint/autolandllm"},
    {"Effect": "Allow", "Action": ["secretsmanager:GetSecretValue"], "Resource": "arn:aws:secretsmanager:*:*:secret:autoland/*"}
  ]
}
```
**RLS en Aurora (extracto):**
```sql
ALTER TABLE consultas ENABLE ROW LEVEL SECURITY;
CREATE POLICY por_tenant ON consultas USING (tenant_id = current_setting('app.tenant'));
-- cada transacción del runtime ejecuta:  SET app.tenant = '<tenant del token>';
```
El rol de ejecución del runtime confía en `bedrock-agentcore.amazonaws.com` (con condiciones `aws:SourceAccount` y
`aws:SourceArn`) y solo puede invocar el modelo, leer sus secretos y escribir en sus log groups.

## 4. Plantillas (DEP-04)
- [`infra/aws/agentcore_main.py`](../../infra/aws/agentcore_main.py): entrypoint `BedrockAgentCoreApp` + `@app.entrypoint`
  con el contrato `{tenant, conversacion, mensaje}`; el tenant lo agrega la Lambda desde el token.
- [`infra/aws/Dockerfile.agentcore`](../../infra/aws/Dockerfile.agentcore): imagen `linux/arm64`, puerto 8080, modo
  producción, secretos desde Secrets Manager.
- Pasos (los ejecuta el equipo con su cuenta): `agentcore configure -e infra/aws/agentcore_main.py -r us-east-1` →
  `agentcore deploy` → `agentcore status` → crear Cognito, API Gateway + Lambda, Aurora (esquemas + RLS), S3, SES,
  EventBridge Scheduler y los log groups por concesionaria.

## 5. Qué cambia del código al pasar a AWS
| Pieza | Variable / módulo | Cambio |
|---|---|---|
| Modelo | `LLM_BACKEND=endpoint` | SageMaker/vLLM OpenAI-compatible |
| Checkpointer | `CHECKPOINTER=postgres` | `PostgresSaver` |
| CRM y trazas | `tools/crm.py`, `governance` | conexión por esquema en vez de archivo por concesionaria |
| RAG | `knowledge.get_vectorstore()` | pgvector (colección por concesionaria) |
| Documentos | `tools/documentos.py` | S3 + Textract |
| Correo | `tools/mensajeria.py` | SES (mismo contrato) |
| Plazos | `PLANIFICADOR=0` | EventBridge Scheduler → Lambda → `chat.reanudar()` |
