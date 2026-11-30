# CRISP-ML(Q) — protocolo de calidad operativo (V3)

Fuente primaria: Studer et al., *Towards CRISP-ML(Q)*, DOI 10.3390/make3020020, https://arxiv.org/abs/2003.05155v2. La adaptación a agentes/LLM no está prescrita literalmente por el paper; se trasladan principios de calidad. No entrenamiento de pesos ni producción institucional. TF-IDF sí ajusta vocabulario/IDF al corpus. Las fases y gates no son cascada; retornos se documentan en Issues. Los siguientes umbrales son propuestas de ingeniería, ratificables en A03 **antes de holdout**.

## 1. Criterios de éxito en tres niveles (A02/A03)

| Nivel | Métrica/criterio | Meta propuesta | Cómo comprobar | Responsable |
|---|---|---|---|---|
| Negocio académico | Completitud de propuestas aplicables | ≥80% de campos válidos; objetivo, método y plan presentes para SUCCESS | rúbrica humana y validador | I3 + I2 |
| Negocio académico | Coherencia pregunta/objetivo, método/datos, evaluación y viabilidad | ≥6/8 en mediana de casos con propuesta completa; reportar todos los casos | cuatro criterios 0–2, dos revisores | I3 + I2 |
| Técnico | Referencias con ID/enlace correcto | 100% para una propuesta marcada SUCCESS; N/A si ninguna, pero ausencia no da éxito si requerida | lookup determinista | I3 |
| Técnico | Recuperación relevante | Precision@5 media ≥0.60 en consultas pertinentes; si hay menos de cinco resultados, mantener denominador 5 | juicio de relevancia humano, separado de casos fuera de corpus | I2 + I3 |
| Técnico | Finalización/robustez | 100% de pruebas de límites/errores deben terminar o devolver fallo explícito; ningún bucle sin control | fixtures y trazas; no equivale a garantía semántica | I1 + I3 |
| Técnico | Datos | 100% de filas admitidas con IDs únicos, campos obligatorios y fuente; medir faltantes | validación corpus | I2 |
| Recursos | Costo | S/0 como meta sin activar facturación sin permiso; registrar plan/cuota real | PoC y registro de llamadas | I1 |
| Recursos | Tope | inicialmente ≤18 llamadas LLM/consulta y presupuesto temporal 180 s, sujetos a A03; aplicar timeouts reales del cliente | logs, errores y latencia | I1 |

Los objetivos son compatibles solo si A01 demuestra que el presupuesto permite los casos y el flujo. Si no, reducir casos/alternativas/turnos antes de congelar. No bajar criterios retrospectivamente. Cumplir estructura no equivale a calidad científica; reportar metas incumplidas. Las reglas críticas (referencias inventadas, restricciones incumplidas, datos privados sin acceso confirmado) impiden SUCCESS. Los casos que solicitan aclaración o indican insuficiencia se evalúan por su comportamiento esperado, no como propuestas completas. No se promete que todas las tesis sean aprobadas por asesor.

## 2. Puertas basadas en riesgos

Por tarjeta: identificar riesgo → evaluar probabilidad/severidad → elegir control → ejecutar prueba → registrar evidencia → estimar riesgo residual → revisor acepta, solicita mitigación o bloquea. A/M/B son ordinales y se justifican con evidencia. Aceptación de un riesgo residual alto requiere decisión explícita del coordinador, limitación en paper y no puede convertir en cumplido un requisito ausente. Cada puerta se registra en `results/qa/gates.csv`; cada riesgo en `risks.csv`; issue y PR enlazan evidencia. No confundir Done de una tarjeta con éxito científico.

| Gate | Riesgos y controles | Evidencia/criterio | Tarjetas |
|---|---|---|---|
| Q1 | inviabilidad API/datos, objetivos incompatibles, falta de capacidad; PoC, muestras y ratificación de métricas | A03 con decisiones, límites, restricciones y riesgos residuales | A01,D01,A02,A03 |
| Q2 | duplicados, faltantes, trazabilidad, fuga de holdout; esquema, hash, dedupe, fit TF-IDF solo en corpus | manifest, tabla de calidad, pruebas y snapshot | D02,D03,D04 |
| Q3 | role flipping, errores de herramienta, referencias falsas, gasto/bucles; parser, allowlist, validación, grounding y límites | mensajes reales y fixtures de fallos, estado no exitoso si falla | M01,V01,M02,M03 |
| Q4 | sesgo evaluador, fuga, diferencias de cómputo, estocasticidad, promedios engañosos; freeze, baseline, revisión ciega, repeticiones y slices | IDs y denominadores, métricas y fallos, comparación honesta | V02,V03 |
| Q5 | instalación no reproducible, fallo de proveedor, interpretación de propuesta como aprobación; clon limpio, aviso al usuario, fallback a evidencia previa | prueba cruzada local, README, guía demo, versión etiquetada | E01,E04 |
| Q6 | fallo sin diagnóstico, datos desactualizados y cobertura baja; logs y procedimiento de actualización/reprueba | trazas, registro de fallos, procedimiento; no se afirma drift real | M03,V03,E04 |

## 3. Evaluación preespecificada

- I3 prepara 3–4 consultas dev y 8–12 holdout, o mínimo 5–6 pares si cuota/plazo insuficiente. Los casos se distribuyen entre normal, ambigua/restringida y fuera de alcance/insuficiente. Son consultas sintéticas de evaluación, no datos de usuarios reales. I3 custodia los casos reservados fuera del repositorio público. La separación es de **consultas y respuestas esperadas**; no es necesario dividir el corpus documental. TF-IDF ajusta su vocabulario e IDF solo con el corpus congelado; las consultas solo se transforman. Registrar el congelamiento según [el plan (§13.2)](PLAN_OPERATIVO.md#132-congelación-experimental-y-mantenimiento), incluida la versión de Python, las librerías y el presupuesto.
- A: monoagente, propuesta + autorrevisión con mismo agente. B: seis roles con validación y grounding. Ambos tienen misma tarea, corpus, herramientas de recuperación y formato. Tope común de recursos si es viable; registrar llamadas, tokens disponibles y latencia. Si no se igualan los presupuestos efectivos, declarar confusión residual. No afirmar causalidad exclusiva. Si una pasada es la única opción de A, decidirlo antes de freeze, no después. No confundir prompt chaining con solicitud de razonamiento privado.
- Seleccionar antes de ejecutar dos casos holdout para repetir dos veces más por configuración, si A03 estima cuota suficiente. No repetir solo casos exitosos. Registrar `repeat_id` y separar resultados principales (primera ejecución por caso) de dispersión de repetidos. Si no se puede repetir, informar que varianza no se estimó. Temperatura baja y seed si soportada son controles, no garantías de determinismo. No inventar tokens cuando proveedor no los reporta.
- I3 enmascara configuración A/B, aleatoriza orden con semilla y conserva mapa privado hasta calificación. I2 e I3 puntúan de manera independiente cuando sea posible; registrar desacuerdos antes de consenso. I3 desarrolló parte de validación: declarar limitación de independencia; revisor externo si disponible, no inventarlo. LLM no sustituye rúbrica humana ni verificación por ID. Medir aceptación mediante revisión del equipo, no afirmar estudio de usuarios.
- Resultados por categoría: n, completitud, coherencia, referencias, latencia y fallos según aplicabilidad; con n pequeño, solo descripción. Precision@5 se mide sobre consultas con relevancia etiquetada y no prueba superioridad si el recuperador es idéntico. Mantener fallos de API en denominador de intentos. Reportar N/A y motivos. Pruebas inyectadas se separan de fallos naturales. Si se modifica tras holdout, declarar versión nueva y reservar nuevos casos; si no hay nuevos, reevaluación exploratoria.
- La calificación humana descrita aquí se realiza después de la ejecución. No es Human-in-the-loop: ese término implica que una intervención humana participa en la ejecución y puede modificar su curso.

## 4. Tolerancia a fallos y mantenimiento (alcance académico)

Timeout de proveedor/herramienta, 429 y formato inválido: reintento acotado dentro del presupuesto y fallo explícito; no loop. No referencias inventadas. Evidencia insuficiente: solicitar aclaración o propuesta parcial. En CLI mostrar aviso: asistencia preliminar; revisar con asesor humano. Ante fallo de red para exposición, mostrar un registro previo real con etiqueta visible; no fingir ejecución. I2 comprueba cambios de fuente/corpus; I1 revisa versiones de modelo/API; I3 prueba de regresión con dev antes de nueva versión y prepara casos nuevos si se evalúa. No hay operación longitudinal ni garantía de detección de concept drift.

## 5. Registro de calidad

`results/qa/risks.csv` es registro vivo; añadir evidencia, riesgo residual y decisión por PR. `results/qa/gates.csv` contiene gate, estado, fecha, evidencia, riesgo residual, revisor y decisión. Si no se ha ejecutado prueba, estado PENDING, nunca PASS. `results/decisions/freeze.json` se genera en V03, no anticipar SHA ni resultados. El plan operativo contiene responsabilidades y tarjetas; este archivo complementa sus criterios, no un segundo Kanban.
