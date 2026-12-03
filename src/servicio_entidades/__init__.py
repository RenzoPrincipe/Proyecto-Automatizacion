"""Servicio de entidades financieras (INT-02, INT-03): un programa APARTE de Autoland.

Hace de API de cada banco o financiera con convenio: recibe expedientes por HTTP, los evalúa (motor automático de la
entidad o una persona en el portal del evaluador) y avisa la respuesta a Autoland por webhook. Tiene su propia base de
datos; Autoland no ve su lógica ni sus tablas, solo su API.

Ejecutar:  uvicorn servicio_entidades.app:app --port 8100   ->  portal en http://127.0.0.1:8100/portal
"""
