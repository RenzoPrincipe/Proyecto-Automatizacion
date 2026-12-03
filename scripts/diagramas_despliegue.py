"""Diagramas de despliegue (DEP-01…03, S12): vista de componentes, vista de arquitectura AWS y aislamiento por tenant.

    python scripts/diagramas_despliegue.py   ->  docs/despliegue/{componentes,arquitectura_aws,aislamiento_tenant}.svg

Reglas de S12: fronteras primero · un componente = una unidad desplegable · servicio real nombrado · interfaz explícita
(protocolo y puerto) · límites de confianza marcados · la flecha es una llamada (quién invoca a quién).
Colores por categoría de AWS (cómputo naranja, base de datos azul, almacenamiento verde, seguridad rojo, integración
rosa, IA turquesa, gestión morado). Los SVG se abren en el navegador y se insertan en Word o se editan en draw.io.
"""
from __future__ import annotations

from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs" / "despliegue"
F = "Segoe UI, Helvetica, Arial, sans-serif"
CAT = {"computo": "#ED7100", "datos": "#C925D1", "almacen": "#7AA116", "seguridad": "#DD344C", "integracion": "#E7157B",
       "ia": "#01A88D", "gestion": "#E7157B", "red": "#8C4FFF", "app": "#2F6FB0", "externo": "#5b6670"}


class Lienzo:
    def __init__(self, w: int, h: int, titulo: str, sub: str):
        self.w, self.h, self.p = w, h, []
        self.p.append(f'<rect width="{w}" height="{h}" fill="#ffffff"/>')
        self.p.append(f'<text x="30" y="42" font-size="24" font-weight="700" fill="#1f2933">{escape(titulo)}</text>')
        self.p.append(f'<text x="30" y="66" font-size="14" fill="#5b6670">{escape(sub)}</text>')

    def frontera(self, x, y, w, h, titulo, color="#8c96a0", relleno="none"):
        self.p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{relleno}" stroke="{color}" '
                      f'stroke-width="2" stroke-dasharray="8 6"/>')
        self.p.append(f'<text x="{x + 14}" y="{y + 22}" font-size="13" font-weight="600" fill="{color}">{escape(titulo)}</text>')

    def caja(self, x, y, w, h, titulo, lineas=(), cat="app", etiqueta=None):
        c = CAT[cat]
        self.p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#fff" stroke="{c}" stroke-width="2"/>')
        self.p.append(f'<rect x="{x}" y="{y}" width="8" height="{h}" rx="3" fill="{c}"/>')
        if etiqueta:
            self.p.append(f'<text x="{x + w - 8}" y="{y + 16}" text-anchor="end" font-size="10" fill="{c}" '
                          f'font-weight="600">{escape(etiqueta)}</text>')
        self.p.append(f'<text x="{x + 18}" y="{y + 24}" font-size="14" font-weight="700" fill="#1f2933">{escape(titulo)}</text>')
        for i, linea in enumerate(lineas):
            self.p.append(f'<text x="{x + 18}" y="{y + 44 + i * 16}" font-size="11.5" fill="#3e4a55">{escape(linea)}</text>')

    def flecha(self, puntos, texto="", color="#4a5560", trazo=""):
        d = "M " + " L ".join(f"{x} {y}" for x, y in puntos)
        guion = ' stroke-dasharray="5 4"' if trazo else ""
        self.p.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.8"{guion} marker-end="url(#f)"/>')
        if texto:
            (x1, y1), (x2, y2) = puntos[len(puntos) // 2 - 1], puntos[len(puntos) // 2]
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            ancho = 6.2 * len(texto) + 10
            self.p.append(f'<rect x="{mx - ancho / 2}" y="{my - 10}" width="{ancho}" height="18" rx="4" fill="#ffffff" '
                          f'stroke="#e1e5ea"/>')
            self.p.append(f'<text x="{mx}" y="{my + 3}" text-anchor="middle" font-size="11" fill="{color}">{escape(texto)}</text>')

    def nota(self, x, y, lineas, w=420):
        self.p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{20 + 16 * len(lineas)}" rx="8" fill="#fffbea" '
                      f'stroke="#e6c35c"/>')
        for i, linea in enumerate(lineas):
            self.p.append(f'<text x="{x + 12}" y="{y + 20 + i * 16}" font-size="11.5" fill="#5b4a12">{escape(linea)}</text>')

    def guardar(self, nombre):
        OUT.mkdir(parents=True, exist_ok=True)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" '
               f'font-family="{F}"><defs><marker id="f" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
               f'markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="#4a5560"/></marker></defs>'
               + "".join(self.p) + "</svg>")
        (OUT / nombre).write_text(svg, encoding="utf-8")
        return OUT / nombre


def componentes():
    c = Lienzo(1500, 800, "Autoland · vista de componentes (independiente del proveedor)",
               "Cada caja es una unidad desplegable; ◯ = interfaz provista (protocolo y puerto); la flecha es una llamada.")
    c.frontera(20, 90, 1460, 120, "Internet · usuarios", "#5b6670")
    c.caja(60, 125, 300, 70, "Cliente (navegador)", ["portal de su concesionaria /c/{id}"], "externo")
    c.caja(420, 125, 300, 70, "Personal (navegador)", ["asesor · jefe · analista · admin"], "externo")
    c.caja(780, 125, 320, 70, "Evaluador de la entidad", ["portal del evaluador"], "externo")
    c.caja(1150, 125, 300, 70, "Correo del cliente", ["recibe acuses, propuestas, avisos"], "externo")
    c.frontera(20, 230, 1150, 550, "Plataforma Autoland (zona de confianza · el tenant se fija aquí)", "#2F6FB0")
    c.caja(60, 270, 330, 100, "Portal web del cliente", ["◯ HTTPS :443 (estático)", "chat SSE · adjuntos · Mis trámites"], "app")
    c.caja(430, 270, 330, 100, "Backoffice del personal", ["◯ HTTPS :443 (estático)", "bandeja HITL · CRM · tablero · analista"], "app")
    c.caja(60, 420, 700, 170, "API y orquestador de agentes", [
        "◯ REST :443  /api/chat (SSE) · /api/bo/* · /api/tramites · /api/documentos",
        "◯ REST :443  /api/entidades/respuesta (webhook firmado X-Token)",
        "Supervisor + AG-01 + AG-02 (LangGraph) · asistente · moderación · Analista (Deep Agent)",
        "Identidad: sesión firmada del personal · tenant por portal/sesión, nunca por el mensaje",
        "Requiere: inferencia · datos · conocimiento · objetos · correo · entidades · eventos"], "computo")
    c.caja(820, 270, 310, 100, "Planificador de plazos", ["◯ eventos de vencimiento", "12 h · 24 h · 4 h · 3 d · 10 d → reanuda"], "integracion")
    c.caja(820, 420, 310, 100, "Servicio de modelo (AutolandLLM)", ["◯ HTTP :11434 (Ollama) / OpenAI-compatible", "Llama 3.2 3B + QLoRA · 16k ctx"], "ia")
    c.caja(60, 640, 220, 110, "Datos transaccionales", ["◯ SQL", "CRM · checkpoints", "trazas · bandeja · plazos"], "datos")
    c.caja(300, 640, 220, 110, "Conocimiento", ["◯ búsqueda vectorial", "una colección por", "concesionaria (RAG)"], "datos")
    c.caja(540, 640, 220, 110, "Documentos", ["◯ objetos", "DNI y boletas (PDF/foto)", "carpeta por conversación"], "almacen")
    c.caja(820, 570, 310, 80, "Observabilidad", ["◯ trazas y métricas (LangSmith opc.)", "salud del chat · alertas"], "gestion")
    c.caja(820, 680, 310, 80, "Correo saliente", ["◯ SMTP :587 / API", "reintentos + alerta"], "integracion")
    c.frontera(1190, 230, 290, 550, "Entidades financieras (externo)", "#5b6670")
    c.caja(1210, 280, 250, 150, "Servicio de entidades", ["◯ REST :8100 /api/expedientes", "(X-Token · convenios por", "concesionaria)", "motor automático o", "portal del evaluador"], "externo")
    c.flecha([(210, 195), (210, 270)], "HTTPS")
    c.flecha([(570, 195), (570, 270)], "HTTPS + sesión")
    c.flecha([(210, 370), (210, 420)], "REST")
    c.flecha([(590, 370), (590, 420)], "REST")
    c.flecha([(760, 470), (820, 470)], "inferencia")
    c.flecha([(975, 370), (975, 395), (700, 395), (700, 420)], "reanudar espera", trazo="1")
    c.flecha([(170, 590), (170, 640)], "SQL")
    c.flecha([(410, 590), (410, 640)], "vector")
    c.flecha([(650, 590), (650, 640)], "objetos")
    c.flecha([(760, 560), (820, 610)], "trazas")
    c.flecha([(760, 580), (790, 580), (790, 720), (820, 720)], "SMTP")
    c.flecha([(1130, 720), (1300, 720), (1300, 195)], "correo")
    c.flecha([(760, 440), (1170, 440), (1170, 355), (1210, 355)], "REST expediente")
    c.flecha([(1335, 430), (1335, 520), (740, 520), (740, 520)], "webhook respuesta", trazo="1")
    c.flecha([(940, 195), (1300, 230), (1330, 280)], "portal evaluador")
    return c.guardar("componentes.svg")


def arquitectura():
    c = Lienzo(1600, 980, "Autoland · vista de arquitectura en AWS (documentada, no desplegada)",
               "Mismos componentes, ahora con servicio real, protocolo y frontera. Región sugerida: us-east-1; todo cifrado con KMS.")
    c.frontera(20, 90, 1560, 110, "Internet", "#5b6670")
    c.caja(60, 120, 250, 65, "Clientes y personal", ["navegador"], "externo")
    c.caja(360, 120, 280, 65, "Amazon Route 53 + AWS WAF", ["DNS · reglas OWASP · rate limit"], "red")
    c.caja(1300, 120, 250, 65, "Entidades financieras", ["APIs de bancos (externo)"], "externo")
    c.frontera(20, 215, 1560, 745, "Nube de AWS · cuenta de producción de la plataforma", "#ED7100")
    c.caja(60, 245, 300, 80, "Amazon CloudFront + S3", ["portal y backoffice estáticos", "HTTPS :443 · OAC"], "red")
    c.caja(400, 245, 300, 80, "Amazon Cognito", ["un grupo por concesionaria", "token con claim tenant_id"], "seguridad")
    c.caja(740, 245, 330, 80, "Amazon API Gateway (HTTP API)", ["autorizador Cognito · /api/* · WAF", "webhook de entidades con firma"], "red")
    c.caja(1110, 245, 230, 80, "AWS Lambda (proxy)", ["invoke_agent_runtime", "(SDK, rol IAM por sesión)"], "computo")
    c.frontera(40, 350, 1060, 300, "VPC privada · subredes privadas (PrivateLink a los servicios)", "#8C4FFF")
    c.caja(60, 385, 470, 120, "Amazon Bedrock AgentCore Runtime", [
        "contenedor ARM64 :8080 (ECR) con el grafo LangGraph", "BedrockAgentCoreApp + @app.entrypoint",
        "supervisor · AG-01 · AG-02 · asistente · analista", "runtime compartido; datos jamás"], "ia")
    c.caja(560, 385, 260, 120, "Amazon SageMaker endpoint", ["AutolandLLM (Llama 3.2 3B + QLoRA)", "ml.g5.xlarge · vLLM", "Bedrock (Claude) opcional", "para el Analista"], "ia")
    c.caja(850, 385, 230, 120, "AgentCore Memory", ["memoria corta (sesión)", "y larga (hechos)", "≈ checkpointer"], "ia")
    c.caja(60, 530, 300, 100, "Aurora Serverless v2 (PostgreSQL)", ["un esquema por concesionaria + RLS", "CRM · checkpoints · trazas", "pgvector (RAG por tenant)"], "datos")
    c.caja(390, 530, 260, 100, "Amazon S3 (documentos)", ["prefijo por concesionaria", "SSE-KMS · ciclo de vida"], "almacen")
    c.caja(680, 530, 400, 100, "Amazon Textract + EventBridge Scheduler", ["OCR de DNI y boletas", "un horario por vencimiento → Lambda → reanudar"], "integracion")
    c.caja(1120, 385, 220, 80, "Amazon SES", ["correo saliente", "identidad verificada"], "integracion")
    c.caja(1120, 480, 220, 80, "AWS Secrets Manager", ["token de entidades", "claves de sesión"], "seguridad")
    c.caja(1120, 575, 220, 80, "AWS KMS", ["cifrado de datos", "y documentos"], "seguridad")
    c.caja(1360, 385, 200, 270, "Amazon CloudWatch", ["un log group por", "concesionaria", "/aws/bedrock-agentcore/", "runtimes/{id}-DEFAULT", "métricas de tokens", "alarmas de salud", "Transaction Search", "(+ LangSmith opc.)"], "gestion")
    c.caja(60, 690, 480, 90, "Amazon ECS Fargate · servicio de entidades (demo)", ["en producción lo reemplazan las APIs reales de cada banco", "REST + portal del evaluador detrás de ALB"], "computo")
    c.caja(580, 690, 300, 90, "Amazon ECR", ["imágenes ARM64 del runtime", "y del servicio de entidades"], "computo")
    c.caja(920, 690, 420, 90, "AWS IAM", ["rol de ejecución del runtime (confianza:", "bedrock-agentcore.amazonaws.com)", "sesión etiquetada con tenant_id (ABAC)"], "seguridad")
    c.nota(60, 810, ["Flujo: CloudFront → API Gateway (Cognito) → Lambda → AgentCore Runtime → modelo / datos / servicios.",
                     "Plazos: EventBridge Scheduler crea un horario por espera (12 h, 24 h, 4 h, 3 d, 10 d) que reanuda el hilo.",
                     "Webhook de la entidad: API Gateway (firma) → Lambda → AgentCore Runtime reanuda el expediente.",
                     "Estimación de factura: ver docs/costos (cada servicio nombrado aquí tiene su línea de costo)."], w=900)
    c.flecha([(310, 152), (360, 152)], "HTTPS")
    c.flecha([(500, 185), (210, 245)], "estático")
    c.flecha([(640, 152), (905, 152), (905, 245)], "/api")
    c.flecha([(740, 285), (700, 285)], "valida token")
    c.flecha([(1070, 285), (1110, 285)], "invoca")
    c.flecha([(1225, 325), (1225, 360), (295, 360), (295, 385)], "SDK · sesión")
    c.flecha([(530, 445), (560, 445)], "HTTPS")
    c.flecha([(820, 445), (850, 445)], "")
    c.flecha([(200, 505), (200, 530)], "SQL")
    c.flecha([(400, 505), (480, 530)], "S3 API")
    c.flecha([(500, 505), (760, 530)], "OCR / horarios")
    c.flecha([(1080, 425), (1120, 425)], "")
    c.flecha([(1340, 425), (1360, 425)], "")
    c.flecha([(300, 650), (300, 690)], "REST", trazo="1")
    c.flecha([(1425, 185), (1425, 360), (1340, 360)], "APIs reales", trazo="1")
    return c.guardar("arquitectura_aws.svg")


def aislamiento():
    c = Lienzo(1300, 670, "Autoland · aislamiento por concesionaria (tenant)",
               "Un runtime compartido; los datos jamás. Si el aislamiento depende del prompt y no de IAM, no hay aislamiento (S12).")
    pasos = [("1 · Identidad", "Amazon Cognito", ["grupo por concesionaria", "token con tenant_id", "(local: portal /c/{id}", "o sesión firmada)"], "seguridad"),
             ("2 · Permisos", "AWS IAM (ABAC)", ["la Lambda asume un rol", "con tag tenant_id", "condición aws:PrincipalTag", "(local: contextvar)"], "seguridad"),
             ("3 · Datos", "Aurora · esquema + RLS", ["SET app.tenant = …", "política RLS por tenant_id", "(local: una base SQLite", "por concesionaria)"], "datos"),
             ("4 · Objetos", "Amazon S3", ["prefijo s3://docs/{tenant}/", "política con", "${aws:PrincipalTag/tenant_id}", "(local: carpeta)"], "almacen"),
             ("5 · Registros y costo", "CloudWatch", ["log group por tenant", "factura atribuible", "sin estimar", "(local: trazas_{tenant})"], "gestion")]
    for i, (paso, servicio, lineas, cat) in enumerate(pasos):
        x = 30 + i * 252
        c.p.append(f'<text x="{x + 6}" y="120" font-size="13" font-weight="700" fill="#5b6670">{escape(paso)}</text>')
        c.caja(x, 130, 232, 150, servicio, lineas, cat)
        if i < 4:
            c.flecha([(x + 232, 205), (x + 252, 205)])
    c.frontera(30, 320, 600, 260, "Tenant · Motor Andino", "#2F6FB0", "#f5f9fd")
    c.frontera(670, 320, 600, 260, "Tenant · Rueda Segura Seminuevos", "#7AA116", "#f7fbf0")
    for x, t in ((50, "motor-andino"), (690, "rueda-segura")):
        c.caja(x, 360, 270, 90, "Esquema / base propia", [f"crm_{t} · trazas_{t}", f"buzon_{t} · plazos_{t}"], "datos")
        c.caja(x + 290, 360, 270, 90, "Conocimiento propio", [f"colección autoland_{t}", "su catálogo, sedes y políticas"], "datos")
        c.caja(x, 470, 270, 80, "Política propia", [f"configs/tenants/{t}.yaml", "umbral, plazos, montos"], "app")
        c.caja(x + 290, 470, 270, 80, "Personal propio", ["usuarios y roles de la", "concesionaria (backoffice)"], "seguridad")
    c.nota(30, 595, ["Prueba en el repositorio: tests/test_aislamiento.py intenta cruzar datos por CRM, código de reserva, anulación,",
                     "trazas, buzón, documentos, reportes, analista y webhook: ninguna vía devuelve datos de otra concesionaria."], w=1240)
    return c.guardar("aislamiento_tenant.svg")


if __name__ == "__main__":
    for f in (componentes(), arquitectura(), aislamiento()):
        print("Generado:", f)
