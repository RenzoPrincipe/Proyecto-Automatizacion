Prueba de punta a punta el flujo de Autoland indicado en $ARGUMENTS (reserva, crédito o ambos) sin GPU:

1. Ejecuta `python -m pytest -q` y reporta fallos.
2. Escribe un script temporal que use `autoland.chat.responder` con `LLM_BACKEND=mock` y `RAG_BACKEND=keyword`, recorriendo el escenario del BPMN (incluye una compuerta HITL con `/rol` y un temporizador con `/avanzar`).
3. Muestra la conversación resultante y el desenlace. Si algo no coincide con el BPMN de `docs/`, propone el cambio en el nodo correspondiente de `src/autoland/graphs/`.
