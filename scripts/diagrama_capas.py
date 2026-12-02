"""Genera el diagrama de las 4 capas del ecosistema LangChain en Autoland (pedido en docs/capas.docx).

    python scripts/diagrama_capas.py        # -> docs/capas_ecosistema_langchain.svg

Estilo de la lámina de referencia (placas apiladas: Core, LangGraph, LangSmith, Deep Agents), pero cada placa
lleva al lado lo que el proyecto usa de verdad en esa capa: los elementos LCEL, el grafo con sus flujos, el
monitoreo con LangSmith y el Deep Agent. El SVG se abre en cualquier navegador, se inserta en Word/PowerPoint
y se puede editar en draw.io, Inkscape o Figma.
"""
from __future__ import annotations

from html import escape
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
W = 2000
PX, PW = 720, 1250                       # panel de detalle (x, ancho)
CX = 360                                 # centro de las placas
FUENTE = "Segoe UI, Helvetica, Arial, sans-serif"
MONO = "Consolas, 'Cascadia Mono', Menlo, monospace"
TEXTO, GRIS = "#1f2933", "#5b6670"
CAPAS = {   # placa (cara superior, lateral izq., lateral der.), acento del panel, fondo del panel
    "deep": ("#8fc28a", "#5f9a5a", "#4e8549", "#3f7d3a", "#f1f8f0"),
    "smith": ("#5a5f80", "#3e4262", "#33374f", "#3b4066", "#f2f3f8"),
    "graph": ("#cfe2f5", "#9cbfe0", "#86acd2", "#2c6aa5", "#f0f6fc"),
    "core": ("#5c6670", "#434b54", "#363d45", "#37414b", "#f3f4f5"),
}
HITL = ("#fde7c8", "#d98a1e")


def t(x, y, s, size=15, peso="normal", color=TEXTO, fuente=FUENTE, ancla="start", estilo="normal"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{fuente}" font-size="{size}" font-weight="{peso}" '
            f'font-style="{estilo}" fill="{color}" text-anchor="{ancla}">{escape(s)}</text>')


def envolver(s: str, ancho: float, size: float, factor: float = 0.53) -> list[str]:
    maximo = max(10, int(ancho / (size * factor)))
    lineas, actual = [], ""
    for p in s.split():
        if actual and len(actual) + 1 + len(p) > maximo:
            lineas.append(actual)
            actual = p
        else:
            actual = f"{actual} {p}".strip()
    return lineas + ([actual] if actual else [])


def item(x, y, ancho, termino, desc, acento, archivo=""):
    """Término (negrita, monoespaciada) + descripción envuelta + archivo en gris. Devuelve (svg, y_final)."""
    out = []
    for linea in envolver(termino, ancho, 15, 0.56):
        out.append(t(x, y, linea, 15, "bold", acento, MONO))
        y += 20
    for linea in envolver(desc, ancho, 14):
        out.append(t(x, y, linea, 14))
        y += 19
    if archivo:
        out.append(t(x, y, archivo, 12.5, color=GRIS, fuente=MONO))
        y += 17
    return "".join(out), y + 12


def columnas(x, y, ancho, cols, acento, sep=36):
    """Varias columnas de items; devuelve (svg, y_final del más largo)."""
    w = (ancho - sep * (len(cols) - 1)) / len(cols)
    out, fin = [], y
    for i, col in enumerate(cols):
        yy = y
        for it in col:
            s, yy = item(x + i * (w + sep), yy, w, *it[:2], acento, *(it[2:] or [""]))
            out.append(s)
        fin = max(fin, yy)
    return "".join(out), fin


def chips(x, y, ancho, etiquetas, relleno, borde, size=13):
    """Fila de pasos «chip → chip» que se envuelve. Una etiqueta que empieza con ⏸ se pinta como espera HITL."""
    out, cx, alto = [], x, 26
    for i, e in enumerate(etiquetas):
        es_hitl = e.startswith("⏸")
        w = len(e) * size * 0.58 + 18
        if cx + w > x + ancho:
            cx, y = x, y + alto + 12
        f, b = HITL if es_hitl else (relleno, borde)
        out.append(f'<rect x="{cx:.1f}" y="{y:.1f}" width="{w:.1f}" height="{alto}" rx="13" fill="{f}" stroke="{b}" stroke-width="1.3"/>')
        out.append(t(cx + w / 2, y + 17.5, e, size, "600" if es_hitl else "normal", TEXTO, MONO, "middle"))
        cx += w
        if i < len(etiquetas) - 1:
            out.append(t(cx + 11, y + 18, "→", 15, "bold", GRIS, ancla="middle"))
            cx += 22
    return "".join(out), y + alto


def flecha(d, rayas=False, color="#4a5560"):
    extra = ' stroke-dasharray="6 5"' if rayas else ""
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6"{extra} marker-end="url(#punta)"/>'


def nodo(cx, cy, w, h, lineas, relleno="#ffffff", borde="#2c6aa5"):
    out = [f'<rect x="{cx - w / 2:.1f}" y="{cy - h / 2:.1f}" width="{w}" height="{h}" rx="9" fill="{relleno}" '
           f'stroke="{borde}" stroke-width="1.6"/>']
    y0 = cy - (len(lineas) - 1) * 8 + 5
    for i, linea in enumerate(lineas):
        out.append(t(cx, y0 + i * 16, linea, 13.5 if i == 0 else 11.5, "bold" if i == 0 else "normal",
                     TEXTO if i == 0 else GRIS, MONO if i == 0 else FUENTE, "middle"))
    return "".join(out)


def grafo_supervisor(ox, oy):
    """Mini grafo del supervisor (supervisor.construir) con sus aristas reales."""
    a = "#2c6aa5"
    o = [f'<rect x="{ox}" y="{oy}" width="610" height="444" rx="12" fill="#ffffff" stroke="#c9dbee"/>',
         t(ox + 16, oy + 26, "Grafo padre · supervisor_autoland", 14, "bold", a),
         t(ox + 16, oy + 44, "graphs/supervisor.py · flechas punteadas = rutas condicionales (Command.goto)", 11.5, color=GRIS)]
    P = lambda x, y: (ox + x, oy + y)  # noqa: E731
    sx, sy = P(305, 78)
    o.append(f'<circle cx="{sx}" cy="{sy}" r="9" fill="#2c6aa5"/>' + t(sx + 16, sy + 5, "START", 12, color=GRIS))
    nodos = {"orq": (305, 128, 230, 44, ["orquestador", "intención calibrada + plan híbrido"]),
             "ag01": (80, 232, 140, 48, ["ag01", "AG-01 Reserva"]),
             "ag02": (230, 232, 140, 48, ["ag02", "AG-02 Crédito"]),
             "gen": (385, 232, 130, 48, ["general", "tool calling + RAG"]),
             "ana": (530, 232, 130, 48, ["analista", "Deep Agent"]),
             "coo": (150, 332, 160, 44, ["coordinador", "siguiente tarea · VIN"]),
             "sin": (350, 332, 140, 44, ["sintesis", "LLM + guardián"])}
    for k, (x, y, w, h, ls) in nodos.items():
        borde = "#3f7d3a" if k == "ana" else a
        relleno = "#eef7ee" if k == "ana" else ("#e8f1fb" if k in ("ag01", "ag02") else "#ffffff")
        o.append(nodo(*P(x, y), w, h, ls, relleno, borde))
    ex, ey = P(545, 332)
    o.append(f'<circle cx="{ex}" cy="{ey}" r="11" fill="none" stroke="#2c6aa5" stroke-width="2"/>'
             f'<circle cx="{ex}" cy="{ey}" r="6" fill="#2c6aa5"/>' + t(ex + 16, ey + 24, "END", 12, color=GRIS))
    X = lambda x: ox + x  # noqa: E731
    Y = lambda y: oy + y  # noqa: E731
    o.append(flecha(f"M{sx},{sy + 9} L{sx},{Y(105)}"))
    for k, x in (("ag01", 80), ("ag02", 230), ("gen", 385), ("ana", 530)):
        o.append(flecha(f"M{X(305)},{Y(150)} C{X(305)},{Y(180)} {X(x)},{Y(180)} {X(x)},{Y(207)}", rayas=True))
    o.append(t(X(560), Y(178), "/investigar", 11, color="#3f7d3a", ancla="middle"))
    o.append(flecha(f"M{X(420)},{Y(128)} L{X(595)},{Y(128)} L{X(595)},{Y(300)} Q{X(595)},{Y(318)} {X(558)},{Y(326)}", rayas=True))
    o.append(t(X(586), Y(146), "aclarar", 11, color=GRIS, ancla="end"))
    o.append(flecha(f"M{X(80)},{Y(256)} L{X(118)},{Y(309)}"))
    o.append(flecha(f"M{X(215)},{Y(256)} L{X(180)},{Y(309)}"))
    o.append(flecha(f"M{X(212)},{Y(312)} C{X(262)},{Y(300)} {X(282)},{Y(285)} {X(268)},{Y(258)}", rayas=True))
    o.append(t(X(300), Y(296), "plan: crédito", 11, color=GRIS))
    o.append(flecha(f"M{X(230)},{Y(332)} L{X(279)},{Y(332)}", rayas=True))
    o.append(flecha(f"M{X(420)},{Y(332)} L{X(532)},{Y(332)}"))
    o.append(flecha(f"M{X(385)},{Y(256)} L{X(535)},{Y(322)}"))
    o.append(flecha(f"M{X(530)},{Y(256)} L{X(545)},{Y(320)}"))
    o.append(flecha(f"M{X(150)},{Y(354)} C{X(150)},{Y(400)} {X(545)},{Y(405)} {X(545)},{Y(345)}", rayas=True))
    o.append(t(X(330), Y(412), "una sola tarea", 11, color=GRIS, ancla="middle"))
    o.append(t(X(16), Y(434), "Mensaje con 2 intenciones → plan reserva → crédito (secuencial, el crédito usa el VIN reservado)",
               11.5, color=GRIS))
    return "".join(o)


def panel(y, clave, numero, titulo, subtitulo, cuerpo):
    """Dibuja el panel de una capa. `cuerpo(x, y, ancho)` devuelve (svg, y_final)."""
    _, _, _, acento, fondo = CAPAS[clave]
    x0, ancho = PX + 30, PW - 60
    contenido, fin = cuerpo(x0, y + 100, ancho)
    alto = fin - y + 16
    marco = (f'<rect x="{PX}" y="{y}" width="{PW}" height="{alto:.0f}" rx="16" fill="{fondo}" stroke="{acento}" stroke-opacity=".35"/>'
             f'<rect x="{PX}" y="{y}" width="10" height="{alto:.0f}" rx="5" fill="{acento}"/>'
             + t(x0, y + 42, f"Capa {numero} · {titulo}", 26, "bold", acento)
             + t(x0, y + 72, subtitulo, 15.5, color=GRIS, estilo="italic"))
    return marco + contenido, alto


def placa(cy, clave, adorno):
    """Placa isométrica (rombo de 560×200 con 34 px de espesor) con un dibujo propio en la cara superior."""
    sup, izq, der, _, _ = CAPAS[clave]
    e = 34
    top, rig, bot, lef = (CX, cy - 100), (CX + 280, cy), (CX, cy + 100), (CX - 280, cy)
    pts = lambda *ps: " ".join(f"{a:.1f},{b:.1f}" for a, b in ps)  # noqa: E731
    o = [f'<polygon points="{pts(lef, bot, (bot[0], bot[1] + e), (lef[0], lef[1] + e))}" fill="{izq}"/>',
         f'<polygon points="{pts(bot, rig, (rig[0], rig[1] + e), (bot[0], bot[1] + e))}" fill="{der}"/>',
         f'<polygon points="{pts(top, rig, bot, lef)}" fill="{sup}" stroke="#ffffff" stroke-opacity=".5" stroke-width="2"/>',
         f'<g transform="matrix(2.8 1 -2.8 1 {CX} {cy - 100})">{adorno}</g>']
    return "".join(o)


NS = 'vector-effect="non-scaling-stroke"'
ADORNOS = {   # dibujos en coordenadas locales 0..100 de la cara superior
    "deep": (f'<rect x="38" y="38" width="24" height="24" rx="2" fill="#3f7d3a" stroke="#e8f5e6" stroke-width="2" {NS}/>'
             f'<rect x="44" y="44" width="12" height="12" fill="#a9d6a4" {NS}/>'
             + "".join(f'<line x1="50" y1="50" x2="{x}" y2="{y}" stroke="#e8f5e6" stroke-width="1.5" {NS}/>'
                       f'<rect x="{x - 7}" y="{y - 7}" width="14" height="14" rx="2" fill="#5f9a5a" stroke="#e8f5e6" stroke-width="1.5" {NS}/>'
                       for x, y in ((14, 18), (84, 22), (78, 84)))),
    "smith": ('<rect x="8" y="10" width="38" height="34" rx="2" fill="#2f3350"/>'
              '<rect x="54" y="10" width="38" height="34" rx="2" fill="#2f3350"/>'
              '<rect x="8" y="54" width="84" height="36" rx="2" fill="#2f3350"/>'
              + "".join(f'<rect x="{14 + i * 7}" y="{40 - h}" width="4" height="{h}" fill="#9fb4ff"/>' for i, h in enumerate((10, 18, 13, 24, 8)))
              + f'<polyline points="12,82 26,70 38,76 52,62 66,68 80,58 88,64" fill="none" stroke="#ffd27a" stroke-width="2" {NS}/>'
              + "".join(f'<rect x="60" y="{15 + i * 9}" width="{26 - i * 6}" height="4" fill="#c7cff5"/>' for i in range(3))),
    "graph": ("".join(f'<line x1="{a}" y1="{b}" x2="{c}" y2="{d}" stroke="#2c6aa5" stroke-width="1.8" {NS}/>'
                      for a, b, c, d in ((20, 22, 50, 22), (50, 22, 80, 22), (50, 22, 50, 50), (20, 22, 20, 78), (50, 50, 80, 78),
                                         (50, 50, 20, 78), (20, 78, 50, 78), (80, 22, 80, 78)))
              + "".join(f'<circle cx="{x}" cy="{y}" r="7" fill="#ffffff" stroke="#2c6aa5" stroke-width="2" {NS}/>'
                        for x, y in ((20, 22), (50, 22), (80, 22), (50, 50), (20, 78), (50, 78), (80, 78)))
              + f'<circle cx="50" cy="50" r="7" fill="{HITL[0]}" stroke="{HITL[1]}" stroke-width="2" {NS}/>'),
    "core": "".join(f'<rect x="{6 + c * 23}" y="{6 + r * 23}" width="19" height="19" rx="1.5" fill="#4b545e" stroke="#7b8692" '
                    f'stroke-width="1" {NS}/>' for r in range(4) for c in range(4)),
}


# ---------------- contenido de cada capa ----------------
def cuerpo_deep(x, y, ancho):
    ac = CAPAS["deep"][3]
    col1 = [("Analista virtual · create_deep_agent()",
             "Agente de gestión para el personal (asesor, jefe, analista), comando /investigar en el chat. Corre en un "
             "hilo propio, solo lee y solo usa cifras agregadas: nunca toca los procesos BPMN ni sus efectos.",
             "src/autoland/agents/analista.py · nodo analista del supervisor"),
            ("Planificación profunda · write_todos",
             "TodoListMiddleware: el agente escribe su lista de tareas y la va marcando; el plan queda en el estado."),
            ("Sistema de archivos virtual · StateBackend",
             "FilesystemMiddleware con ls, read_file, write_file, edit_file, glob y grep (sin execute ni delete): "
             "borradores e informe viven dentro del estado del agente.")]
    o, y1 = columnas(x, y, ancho * 0.48, [col1], ac)
    # subagentes como mini diagrama
    sx, sw = x + ancho * 0.52, ancho * 0.48
    o += t(sx, y, "Subagentes con contexto aislado (herramienta task)", 15, "bold", ac, MONO)
    o += nodo(sx + sw / 2, y + 40, 230, 40, ["analista_virtual", "planifica y delega"], "#eef7ee", ac)
    subs = [("datos-crm", ["consultas_agrupadas", "expedientes_agrupados", "inventario_agrupado", "crm_resumen"]),
            ("auditor-decisiones", ["decisiones_resumen", "feedback_resumen", "trazas_eventos"]),
            ("politicas", ["politicas_buscar (RAG)"])]
    cw = (sw - 20) / 3
    for i, (n, herrs) in enumerate(subs):
        cx = sx + cw / 2 + i * (cw + 10)
        o += flecha(f"M{sx + sw / 2},{y + 60} C{sx + sw / 2},{y + 85} {cx},{y + 85} {cx},{y + 104}", color=ac)
        o += nodo(cx, y + 126, cw, 40, [n, "subagente"], "#ffffff", ac)
        for j, h in enumerate(herrs):
            o += t(cx, y + 166 + j * 18, h, 12.5, color=TEXTO, fuente=MONO, ancla="middle")
    o += t(sx, y + 260, "Herramientas de solo lectura con listas blancas (Literal) en sus argumentos.", 13.5, color=GRIS)
    s, y2 = item(sx, y + 292, sw, "Salvaguardas",
                 "Corte max_pasos = 60 (recursion_limit); guardián de hechos: toda cifra del informe debe venir de una "
                 "herramienta, si no se entrega el informe determinista. Modelo propio: ANALISTA_MODEL / ANALISTA_ENDPOINT_URL.",
                 ac, "tests/test_analista.py")
    return o + s, max(y1, y2)


def cuerpo_smith(x, y, ancho):
    ac = CAPAS["smith"][3]
    col1 = [("Trazas de cada conversación",
             "chat._cfg(): run_name «autoland_chat», tags [autoland], metadata.thread_id. Cada cadena LCEL tiene su "
             "run_name (cadena_texto, estructurada_<Esquema>, cadena_rag, analista_virtual).", "src/autoland/chat.py"),
            ("LangChainTracer + anonimizador de datos personales",
             "Envía la traza al proyecto «autoland» en smith.langchain.com; DNI, celular y correo se enmascaran "
             "(knowledge/pii.py) antes de salir de la PC.", "scripts/traza_langsmith.py"),
            ("Log milisegundo a milisegundo",
             "Árbol de runs con inicio, desfase y duración; la pausa del interrupt HITL aparece como PAUSA. "
             "Ejecución enviada: 3 trazas · 106 runs · 874 ms.", "reportes/langsmith/traza_*.log")]
    col2 = [("Feedback humano (HITL) · create_feedback",
             "Cada aprobación o corrección del jefe de ventas o del analista queda asociada a la decisión que propuso el modelo.",
             "src/autoland/governance/__init__.py"),
            ("Evaluación continua · langsmith.evaluate",
             "Dataset autoland-eval con evaluadores exactitud y juez_llm (LLM-as-judge, salida Pydantic Veredicto); "
             "--local sin cuenta.", "scripts/eval_langsmith.py · governance/evaluacion.py"),
            ("Gobierno propio complementario",
             "trazas.sqlite y registro de decisiones enmascarados: base del reporte A9 y del bucle de calibración "
             "con el feedback HITL.", "scripts/calibrate.py · src/autoland/reporting/")]
    return columnas(x, y, ancho, [col1, col2], ac)


def cuerpo_graph(x, y, ancho):
    ac = CAPAS["graph"][3]
    o = grafo_supervisor(x, y)
    col = [("StateGraph + estados tipados",
            "Estado (supervisor), EstadoReserva, EstadoCredito; subgrafos con input_schema=Entrada y "
            "output_schema=Salida (aislamiento de contexto).", "graphs/state.py"),
           ("Command(update, goto)",
            "Un nodo por tarea BPMN; cada nodo decide su ruta y declara sus destinos con Command[Literal[...]]."),
           ("Send · ejecución paralela",
            "A1 consulta las 4 sedes, A2 el precio y A4 el acuse a la vez; A5 lanza un worker por documento; fan-in en *_consolidar."),
           ("interrupt + Command(resume) · HITL",
            "Nodo esperar: 4 puntos HITL en AG-01 y 6 en AG-02; quién reanuda lo decide politica.puede() (policy.yaml)."),
           ("Checkpointer + thread_id",
            "SqliteSaver (local) · InMemorySaver · PostgresSaver (AWS); update_state (/corregir), get_state_history "
            "(/historial), stream(subgraphs=True) → SSE.")]
    s, y1 = columnas(x + 640, y, ancho - 640, [col], ac)
    o += s
    yy = max(y + 466, y1) + 6
    rel, bor = "#ffffff", "#7fa7cf"
    o += t(x, yy, "Subgrafo ag01_reservas · AG-01 Atender la consulta de reserva (graphs/reserva.py)", 15, "bold", ac)
    s, yy = chips(x, yy + 14, ancho, ["r_extraer", "r_validar", "⏸ datos del cliente", "r_registrar", "r_orquestar",
                                      "Send: r_disp ×4 sedes ∥ r_precio ∥ r_acuse", "r_consolidar",
                                      "⏸ asesor: disponibilidad", "r_alternativa (A3)", "⏸ asesor: alternativa", "r_bloquear",
                                      "r_descuento", "⏸ jefe: descuento > 5 %", "r_propuesta", "⏸ cliente 12 h / 24 h",
                                      "r_respuesta", "r_confirmar | r_liberar"], rel, bor)
    o += s
    yy += 34
    o += t(x, yy, "Subgrafo ag02_expedientes · AG-02 Gestionar el expediente de crédito (graphs/credito.py)", 15, "bold", ac)
    s, yy = chips(x, yy + 14, ancho, ["c_extraer", "c_validar", "⏸ datos del cliente", "c_idempotencia", "c_vehiculo",
                                      "c_registrar", "c_orquestar", "Send: c_doc × documento ∥ c_acuse", "c_consolidar",
                                      "⏸ analista: corregir datos", "c_decidir (A6)", "⏸ analista: decisión crítica",
                                      "c_enviar (3 intentos)", "c_respuesta", "⏸ entidad 10 d / documento 3 d",
                                      "aprobado | rechazado"], rel, bor)
    o += s
    yy += 26
    o += (f'<rect x="{x}" y="{yy - 13}" width="22" height="16" rx="8" fill="{HITL[0]}" stroke="{HITL[1]}"/>'
          + t(x + 30, yy, "= nodo esperar (interrupt): pausa HITL o del cliente; el estado queda en el checkpointer y se "
                          "reanuda en el mismo thread_id.", 13, color=GRIS))
    return o, yy + 8


def cuerpo_core(x, y, ancho):
    ac = CAPAS["core"][3]
    rel, bor = "#ffffff", "#8b96a1"
    o = t(x, y, "Cadenas del proyecto (llm/cadenas.py · knowledge/rag.py)", 15, "bold", ac)
    filas = [("cadena_texto", ["ChatPromptTemplate", "get_llm()", "StrOutputParser", "RunnableLambda(limpiar)", ".with_fallbacks"]),
             ("cadena_json", ["ChatPromptTemplate", "get_llm()", "StrOutputParser", "RunnableLambda(extraer_json)", ".with_fallbacks"]),
             ("cadena_estructurada", ["ChatPromptTemplate", "llm.with_structured_output(Esquema)", "Pydantic", ".with_fallbacks"]),
             ("cadena_rag", ["RunnableParallel(docs=retriever, pregunta=RunnablePassthrough())", ".assign(respuesta=prompt | llm | parser)"])]
    yy = y + 16
    for nombre, pasos in filas:
        o += t(x, yy + 18, nombre, 14, "bold", ac, MONO)
        s, yy = chips(x + 190, yy, ancho - 190, pasos, rel, bor)
        o += s
        yy += 12
    yy += 24
    col1 = [("ChatPromptTemplate",
             "[SystemMessage literal, («human», «{entrada}»)]: el mismo formato del entrenamiento QLoRA."),
            ("ChatModel intercambiable · get_llm()",
             "Llama 3.2 3B + QLoRA (hf) · ChatOllama (GGUF Q4_K_M) · ChatOpenAI (endpoint) · MockChat (pruebas)."),
            ("StrOutputParser + RunnableLambda", "limpiar, extraer_json y validar_<Esquema>.")]
    col2 = [("with_structured_output + Pydantic",
             "ConsultaReserva, SolicitudCredito, DocumentoExtraido, AlternativaPropuesta, EntidadPropuesta, "
             "PlanSupervisor y Veredicto (llm/esquemas.py)."),
            ("with_fallbacks", "Si el LLM falla, respaldo determinista: el flujo nunca depende de una alucinación."),
            ("invoke · batch · stream", "ask / estructurado (.invoke), ask_lote y eval_model.py (.batch), ask_stream (.stream).")]
    col3 = [("RAG", "RecursiveCharacterTextSplitter (400/40) → Chroma o KeywordRetriever (BaseRetriever) → "
                    "RunnableParallel + RunnablePassthrough + .assign."),
            ("Tool calling", "@tool con args_schema (crm_precio, crm_disponibilidad, crm_inventario, politicas_buscar…) "
                             "→ bind_tools → tool_calls → ToolMessage (agents/consultor.py)."),
            ("Regla de oro", "El LLM propone y las reglas validan: catálogo, rangos y guardián de hechos.")]
    s, fin = columnas(x, yy, ancho, [col1, col2, col3], ac, sep=30)
    return o + s, fin


def svg() -> str:
    capas = [("deep", 4, "Deep Agents (Harness)", "Infraestructura preconfigurada para tareas complejas y subagentes", cuerpo_deep),
             ("smith", 3, "LangSmith (Observabilidad)", "Gobernanza: trazabilidad de cada paso, feedback humano y evaluación continua", cuerpo_smith),
             ("graph", 2, "LangGraph (Orquestación)", "Motor runtime de flujos cíclicos con esperas HITL y memoria de estado persistente", cuerpo_graph),
             ("core", 1, "LangChain Core (Fundación)", "Bloques de construcción modulares: toda llamada al LLM es una cadena LCEL prompt | llm | parser", cuerpo_core)]
    y, partes, placas, centros = 175, [], [], []
    for clave, num, titulo, sub, cuerpo in capas:
        s, alto = panel(y, clave, num, titulo, sub, cuerpo)
        partes.append(s)
        cy = y + min(alto / 2, 230)
        centros.append(cy)
        placas.append(placa(cy, clave, ADORNOS[clave]))
        # conector panel -> placa
        partes.append(f'<polyline points="{PX - 4},{y + 34} {PX - 50},{y + 34} {CX + 205},{cy - 20}" fill="none" '
                      f'stroke="#33404d" stroke-width="2"/><circle cx="{CX + 205}" cy="{cy - 20}" r="5" fill="#33404d"/>')
        y += alto + 34
    alto_total = y + 70
    guias = "".join(f'<line x1="{x}" y1="{centros[0]}" x2="{x}" y2="{centros[-1] + 34}" stroke="#9aa5b1" '
                    f'stroke-dasharray="5 6" stroke-width="1.5"/>' for x in (CX - 280, CX + 280))
    flechas_v = "".join(t(CX - 300, (a + b) / 2, "▲", 16, color="#9aa5b1", ancla="middle") for a, b in zip(centros[1:], centros))
    cab = (t(40, 62, "Autoland sobre el ecosistema LangChain: las 4 capas", 40, "bold", TEXTO)
           + t(40, 100, "Atención de reservas (AG-01) y expedientes de crédito (AG-02) de la concesionaria · cada capa con lo "
                        "que el proyecto usa de verdad", 18, color=GRIS)
           + t(40, 130, "Cada capa se apoya en la de abajo: Deep Agents corre sobre LangGraph; LangSmith observa todo; "
                        "LangGraph orquesta cadenas LCEL de LangChain Core.", 15, color=GRIS))
    pie = t(40, alto_total - 30, "Transversal: herramientas MCP (mcp_servers/serve.py + langchain-mcp-adapters, MCP_TOOLS=1) · "
                                 "política determinista configs/policy.yaml · modelo Llama 3.2 3B Instruct + QLoRA. "
                                 "Generado con scripts/diagrama_capas.py.", 13, color=GRIS)
    defs = ('<defs><marker id="punta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            '<path d="M0,0 L10,5 L0,10 z" fill="#4a5560"/></marker></defs>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{alto_total:.0f}" viewBox="0 0 {W} {alto_total:.0f}">'
            f'<title>Autoland: 4 capas del ecosistema LangChain</title>{defs}'
            f'<rect width="100%" height="100%" fill="#ffffff"/>{cab}{guias}{flechas_v}{"".join(placas)}{"".join(partes)}{pie}</svg>')


def main() -> None:
    destino = RAIZ / "docs" / "capas_ecosistema_langchain.svg"
    destino.write_text(svg(), encoding="utf-8")
    print(f"Diagrama: {destino}")


if __name__ == "__main__":
    main()
