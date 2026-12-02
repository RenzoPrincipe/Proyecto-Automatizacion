Agrega al grafo de Autoland el nodo descrito en $ARGUMENTS siguiendo las convenciones del proyecto:

- Un nodo por tarea BPMN en `src/autoland/graphs/reserva.py` (AG-01) o `credito.py` (AG-02); devuelve `Command(update=..., goto=...)` y declara sus destinos en la firma (`-> Command[Literal[...]]`); si es el retorno de una espera, agrégalo a `RETORNOS`. Actualiza `tests/test_grafo.py`.
  Regístralo en `NODOS` del subgrafo. Si guarda datos nuevos, agrega la clave al estado privado (`EstadoReserva` o
  `EstadoCredito` en `graphs/state.py`), no al `Estado` del supervisor.
- Si el nodo llama al LLM, usa las cadenas LCEL de `autoland.llm` (`ask`, `estructurado` con un esquema de `llm/esquemas.py`) y valida la salida con reglas.
- Esperas humanas o de reloj: deja `espera = {tipo, retorno, roles, descripcion}` y ve a `esperar`; el nodo de `retorno` valida rol con `politica.puede()`.
- Decisiones con `autoland.decision` (nunca un umbral de negocio dentro de un prompt); registra con `governance.registrar_decision` y traza con `governance.trazar`.
- Mensajes al cliente con `conversacional.enviar(tipo, ctx, ...)`; si es un tipo nuevo, agrégalo a PLANTILLAS y a `scripts/generate_data.py`.
- Agrega una prueba en `tests/` y ejecuta `python -m pytest -q`.
