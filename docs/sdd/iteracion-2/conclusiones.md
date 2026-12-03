# Conclusiones · Iteración 2 (GOB-02) — borrador para revisión del equipo

## 1. Lo logrado
- **Una plataforma, tres concesionarias aisladas.** El mismo motor atiende a Autoland Norte, Motor Andino y Rueda
  Segura con su política, catálogo, sedes, conocimiento, entidades y personal propios. Ningún dato cruza: cada
  concesionaria tiene su base y una prueba intenta cruzar datos por cada vía de acceso (`test_aislamiento.py`).
- **Demo sin simulaciones.** El cliente usa el portal de su concesionaria (chat con adjuntos y «Mis trámites»); el
  personal decide en el backoffice con su sesión y rol; el banco responde desde su propio servicio; los avisos llegan por
  correo y los plazos corren con la hora real.
- **Deep Agents identificados y con frenos.** Solo el Analista virtual es un Deep Agent (trabajo abierto y de solo
  lectura); AG-01 y AG-02 siguen siendo grafos deterministas porque tienen efectos y deben respetar el BPMN. Sus 4
  pilares están documentados con el código (el plan en `estado["todos"]`, la memoria en `estado["files"]` y el
  checkpointer del hilo `::analista`) y sus 4 frenos están probados.
- **Despliegue diseñado** (componentes, arquitectura AWS con AgentCore y aislamiento por tenant con IAM y RLS) y
  **costos con supuestos explícitos** en un libro recalculable.

## 2. Lo medido
| Indicador | Resultado |
|---|---|
| Pruebas automáticas | 296 en verde |
| Analista virtual, suite 60/25/15 (30 casos × 2 prompts, modelo real) | 64,2 global con v1 y v2; 100 % privacidad y formato; 93,8 en adversos. **Ninguna investigación terminó por sí sola**: 60/60 las cortó un freno y se entregó el informe determinista |
| Tokens por conversación (modelo real) | 872 en promedio |
| Costo por conversación en AWS | US$ 0,24 (dominado por la GPU siempre encendida) |
| TCO a 3 años de la plataforma | US$ 86 229; la nube es el 50 % y el resto es trabajo de personas |
| ROI de una concesionaria (base, 50 % de recuperación) | −7 % el año 1, recupera en 12,9 meses, VAN +S/ 1 580; conservador −44 %, optimista +21 % |
| Rentabilidad de la plataforma (3 → 6 → 10 concesionarias) | VAN US$ 68 439, ROI 112 % a 3 años, margen 74 % el año 3 |

## 3. Límites conocidos (lo que no se debe exagerar)
1. **El modelo local de 3B no sostiene un Deep Agent.** Con la ventana ampliada planifica y delega, pero sus sub-agentes
   repiten la misma consulta hasta que un freno los corta. El sistema siempre responde bien gracias a la terminación
   determinista, pero el agente no aporta un análisis propio. Por la misma razón la medición no distinguió el prompt
   de 12 bloques del anterior: se mantiene v1 hasta probar con un modelo capaz.
2. **El modelo se entrenó con el catálogo de Autoland Norte.** En las otras concesionarias las reglas cubren sus sedes;
   reentrenar con datos de las tres mejoraría la extracción.
3. **Con el volumen actual, autoalojar el modelo no es económico:** la GPU encendida cuesta US$ 1 028 al mes, cuando los
   mismos tokens en un modelo administrado (Claude Haiku) costarían unos US$ 6,49. Autoalojar conviene a gran escala o
   en hardware más barato.
4. **El precio decide el ROI del cliente:** con S/ 3 000 al mes la concesionaria solo gana en el escenario optimista; el
   precio que deja su ROI en cero en el escenario base es S/ 2 763.
5. El despliegue en AWS está diseñado y con plantillas, **no ejecutado**; las tarifas deben verificarse en la calculadora.

## 4. Siguientes pasos recomendados
1. **Decisión del equipo (2026-12-03): el Analista se mantiene con el modelo local.** El sistema responde siempre con el
   informe determinista (correcto y verificable). Si más adelante se quiere un análisis propio del agente, el código ya
   admite un modelo administrado solo para el Analista (`ANALISTA_MODEL`) y la suite permite medirlo.
2. Fijar el precio de suscripción con la sensibilidad del libro (entre S/ 2 000 y S/ 2 800 para que el cliente gane en
   el escenario base).
3. Servir el modelo de chat en una instancia más barata o en un endpoint sin servidor, o evaluar un modelo administrado
   para todo el chat, comparando calidad con `eval_model.py` y la batería de robustez.
4. Reentrenar el modelo con conversaciones reales anonimizadas de las tres concesionarias.
5. Ejecutar el despliegue en AWS siguiendo `docs/despliegue/README.md` en una cuenta del equipo.
