"""Entrypoint de Amazon Bedrock AgentCore Runtime para Autoland (DEP-04 · plantilla lista, NO desplegada).

Envuelve el grafo LangGraph (supervisor + AG-01 + AG-02 + asistente + analista) con `BedrockAgentCoreApp`, como pide
la guía de despliegue de S12. El runtime es compartido por todas las concesionarias; el tenant NO viaja en el texto:
lo fija la Lambda proxy a partir del claim `tenant_id` del token de Cognito (contexto de la invocación).

Probar en local (requiere `pip install bedrock-agentcore`):
    python infra/aws/agentcore_main.py
    curl -X POST http://localhost:8080/invocations -H "Content-Type: application/json" \
         -d '{"tenant": "motor-andino", "conversacion": "c1", "mensaje": "quiero reservar un Creta en Cusco"}'
Desplegar (lo hace el equipo, con su cuenta):
    agentcore configure -e infra/aws/agentcore_main.py -r us-east-1   # genera .bedrock_agentcore.yaml y el rol IAM
    agentcore deploy                                                  # compila ARM64 en CodeBuild y publica
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from bedrock_agentcore.runtime import BedrockAgentCoreApp  # noqa: E402

from autoland import tenant  # noqa: E402
from autoland.chat import responder  # noqa: E402

app = BedrockAgentCoreApp()


@app.entrypoint
def invocar(payload: dict, context=None) -> dict:
    """Contrato: {tenant, conversacion, mensaje} → {mensajes, espera, desenlace}.

    `tenant` lo agrega la Lambda proxy desde el token (claim tenant_id), nunca el cliente; aquí se valida igual."""
    t = payload.get("tenant") or ""
    if not tenant.valido(t):
        return {"error": "concesionaria desconocida"}
    conversacion = str(payload.get("conversacion") or getattr(context, "session_id", "") or "sin-sesion")
    if ":" in conversacion:
        return {"error": "identificador de conversación inválido"}
    with tenant.usar(t):
        r = responder(tenant.hilo(t, conversacion), str(payload.get("mensaje") or payload.get("prompt") or ""))
    return {"mensajes": r["mensajes"], "espera": r.get("espera"), "desenlace": r.get("desenlace")}


if __name__ == "__main__":
    app.run()  # expone POST /invocations y GET /ping en :8080, como el runtime administrado
