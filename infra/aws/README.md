# Despliegue en AWS

La documentación completa del despliegue (vista de componentes, arquitectura AWS, aislamiento por concesionaria,
política IAM y RLS) está en [`docs/despliegue/README.md`](../../docs/despliegue/README.md). Este directorio tiene las
plantillas listas para el equipo, **no desplegadas**:

- `agentcore_main.py` — entrypoint de Amazon Bedrock AgentCore Runtime (`BedrockAgentCoreApp` + `@app.entrypoint`).
- `Dockerfile.agentcore` — imagen `linux/arm64` en el puerto 8080.

```powershell
pip install bedrock-agentcore bedrock-agentcore-starter-toolkit
agentcore configure -e infra/aws/agentcore_main.py -r us-east-1
agentcore deploy
```
