# 11 · Dictamen de revisión técnica v1.4

> **Ejecución v1.6 (Flash + MCP):** Los 16 hallazgos se comprueban en el código local antes de corregir; la microtarea asociada aporta prueba o justifica no aplicar. No volver a auditar toda la arquitectura ni resolver hallazgos por etiquetas. 12 es un protocolo de ejecución, no una nueva lista de riesgos del producto. Los hallazgos de esta auditoría se preservan; un MCP no sustituye la revisión del código y la regresión.

**7-dic-2026 · Documento de revisión, no segunda matriz normativa.** La fuente de aceptación sigue siendo 05 y las cláusulas integradas en 00–10. Leer este documento al retomar el cierre. No ejecutarlo como un proyecto adicional ni volver a auditar sin motivo.

## 1. Decisión de arquitectura

Mantener aplicación local Tkinter/ttk + CLI, núcleo analítico TF-IDF/coseno, AutoGen 0.2.40/CAMEL 0.2.80, Gemini Developer API 3.1 Flash-Lite sujeto a preflight, validación Python + revisión semántica acotada y notebook Colab CPU offline en inferencia. Una fuente de ingeniería modular y monolito derivado. Es la alternativa de menor riesgo para el alcance académico y el trabajo ya efectuado. No es una certificación ni prueba de optimalidad mundial. La aplicación tiene un solo usuario: estudiante adulto. El profesor de Analítica de Datos evalúa el proyecto y su notebook, no usa la app como actor ni revisor de tesis. Paper/presentación fuera de alcance.

## 2. Hallazgos y decisiones verificables

| ID de revisión (no criterio nuevo) | Hallazgo y naturaleza | Decisión / ubicación / verificación |
|---|---|---|
| S01 | Observado: `specify_task` copia constraints del request, CLI histórico envía campos vacíos. Demos locales informadas no llegaron al diálogo. | Validar request y revisar monolito, no asumir causa del segundo fallo. 02/R01–R05. |
| S02 | Observado: parser TaskSpec `json.loads`, tipos de 4 campos; duplicados/NaN son riesgo del parser estándar, no incidente demostrado. | Validación estricta y tamaño, sin reparar semánticamente respuestas. 02/R04. |
| S03 | Observado: EvidencePack sí llega a ambos roles, herramientas reciben `config.data_engine` condicional. Líneas preliminares no llegan por despacho histórico. | Mismo motor y contexto preliminar separado; no ampliar universo de citas. 09/R15–R17. |
| S04 | Observado: Grounding aparece como `local_protocol` en `_M02Roles`, mientras PC4 pide Grounding (AutoGen). | Comprobar distribución; adaptar callback determinista conversable real si persiste, cero LLM adicional. 09/R15/R18. |
| S05 | Observado: control K tiene fallback por regex cuando falla función principal; informe se genera antes del dictamen K. Riesgo de PASS degradado o reporte incoherente; falta prueba en monolito. | Prueba negativa y salida definitiva coherente, fallo de K bloquea SUCCESS. 02/R07/R18/U07–U11. |
| S06 | Observado: `trace_{request_id}.jsonl` se abre con `w`, demos compartían CLI; riesgo de colisión/path no seguro si se admite ID no confiable. | ID generado por adaptador y ruta confinada, escritura atómica, guardado visible. 02/R11/D04. |
| S07 | Observado: `run_bilateral` comprueba marcadores y cierre; no prueba rol semántico correcto. Auditoría semántica usa mismo modelo. | No afirmar independencia humana ni éxito por marcador; fixtures negativos y límites. 09/R18/N17. |
| S08 | Observado: retry y métricas históricos no siempre distinguen intentos/retries; budget se inicia en TaskSpec. Riesgo de sobrepaso en preparación/HTTP. | Un guard y deadline lógico desde inicio, telemetría fiel. 02/10/R12/O04–O07. |
| S09 | Riesgo de diseño: bytes/min no son tokens; cuota/plan no verificables desde clave. | Proxy volumen independiente, preflight manual, sin pings ni fallback pagado. 10/O01/O07/O11. |
| S10 | Riesgo de seguridad: instrucciones en abstract/LLM, herramientas coercionadas, salida ejecutable, credencial y links. No ataque observado. | Allowlist y tipos, fixtures directos/indirectos en temporal, texto no ejecutable, TLS y redacción. 02/03/09/10/R16/O02/O09. |
| S11 | Riesgo científico: confundir índice fijo con predictor, score con pertinencia, o pruebas con calidad. | Evaluación separada, P@5 etiquetada, no métricas supervisadas inventadas. 04/N05/N09/N17. |
| S12 | Riesgo científico: V03 sin repeticiones/juicios humanos y dos TLS; agregados no dan distribuciones individuales. | Preservar denominadores y amenazas, no superioridad ni significancia. 04/N10. |
| S13 | Riesgo UX: configuración y detalles operativos sobrecargan al estudiante. | Configuración única de sesión, consulta libre, modo local, información técnica secundaria. 03/U03/U05/U12/O10. |
| S14 | Riesgo reproducibilidad: pins directos no fijan transitivas; Colab variable; dos implementaciones divergentes. | Lock real, paridad, bundle mínimo, kernel limpio y prueba Colab efectiva. 04/06/N07/N12/D03/D04. |
| S15 | Riesgo proceso: más especificaciones y 69 criterios pueden inducir 69 tareas, auditoría infinita y sobreingeniería. | WIP 1 y 8 CF; una prueba puede cubrir varios criterios. No añadir requerimientos ni modificar lo que ya pasa. 01/05. |
| S16 | Riesgo de suministro/archivo: dependencias vulnerables, manifest auto-referente o ZIP inseguro. | Revisión proporcional y pruebas, allowlist, rutas/tamaño, sin garantía criptográfica no sustentada. 06/10/D04/D05. |

S01–S08 tienen sustento en snapshot y/o logs ya inspeccionados; la implementación local debe verificarse. S09–S16 son riesgos/decisiones de ingeniería, no fallos ya observados. Referencias exactas en 07. No certificar cumplimiento OWASP/NIST ni afirmar que no quedan defectos.

## 3. Qué NO hacer (decisiones de descarte)

- No reemplazar toda la arquitectura por un framework más nuevo ni usar 6 modelos diferentes para aparentar agentes. No convertir Grounding en otro consumidor de cuota; su callback determinista satisface función y transporte si se integra y prueba.
- No inventar RAG semántico, fine-tuning, clasificación, predicción, embeddings, crawling o entrenamiento para decorar el notebook. No confundir metodología de ThesisAgent con tesis que sugiere al estudiante.
- No exigir todas las gráficas en la app, ni construir panel docente, ni hacer Colab un servidor. No crear login, DB, instalador pesado o API gateway.
- No alterar el experimento ni repetir holdout, buscar SUCCESS a fuerza de llamadas, esconder resultados negativos, crear datos/juicios falsos o simular producción. No migrar proveedor sin autorización y pruebas.
- No introducir sistemas de cuotas globales: límite local y preflight son suficientes para prototipo, con riesgo externo explícito. No afirmar que la app certifica billing ni que 180 s es garantía de wall time.

## 4. Orden de valor

1. CF-01: conciliar versión y evidencia existente. Verificar qué hallazgos ya resolvió el agente; preservar trabajo.
2. CF-02/03: una ruta integrada offline, restricciones, parser, evidencia, Grounding, validación y reporte final. Aplicar guard/seguridad y probar caminos negativos antes de usar Gemini.
3. CF-04: UX simple sobre motor real, tres recorridos, sin simular contenido.
4. CF-05: notebook y bundle con código real, 6 fases, 29 bloques, 18 grupos de visualización, interpretación y handoffs, contraste científico y ejecución local. La demostración Colab real es gate independiente.
5. CF-06/07/08: distribución limpia, una prueba viva autorizada, Colab real y acta con pendientes. Si no hay recursos/red/cuota, dejar candidato con limitación honesta y utilizar evidencia autorizada previa; no declarar entrega aceptada.

No exigir un documento nuevo por cada punto. 08 registra evidencia y 05 estados. La tarea termina en los gates, no cuando el agente produce un informe de actividad.

## 5. Límites de la revisión

Se revisaron la v1.3, el enunciado ya recuperado, código modular histórico y fuentes primarias reconsultadas. No se inspeccionó el monolito local actual, ni se ejecutó el software, ni se verificó la cuota del proyecto, ni se construyó o ejecutó el notebook. Este ZIP contiene especificaciones, no entregables implementados. No se leyó holdout ni se cambió ningún archivo del proyecto real. Las decisiones aquí descritas son para validar e implementar en la rama posterior a V03, no resultados experimentales nuevos. Prioridad: corregir solo defectos confirmados o robustez que tenga prueba, conservar todo lo que ya funciona.