# 02 · Contratos técnicos, diagnóstico y arquitectura de integración

> **Ejecución v1.6 (Flash + MCP):** Para diagnosticar, ubicar primero función/contrato y reproducir un caso focalizado offline. Leer por secciones según la ruta 12; no cargar el monolito entero ni regenerarlo después de cada edición. Mantener fuente modular única, exportar y comparar el artefacto en checkpoints CF-03/06. Los tests y el código local son la autoridad sobre firmas y rutas reales. CodeGraph orienta navegación; comprobar implementación y tests. Context7 solo si hay duda de API de versión instalada; Engram no acredita corrección.

## 1. Diseño vinculante

```mermaid
flowchart TD
 U[GUI estudiante] --> A[Adaptador común de request]
 C[CLI reproducible] --> A
 A --> P[run_pipeline]
 P --> T[Task Specifier CAMEL]
 T -->|Aclaraciones reales| O[RunResult]
 T -->|Tarea utilizable| E[Grounding + EvidencePack]
 E --> M[Coordinador y analista AutoGen / CAMEL]
 M --> V[Validación Python + auditoría semántica]
 V -->|Crítico corregible y presupuesto| G[Grounding correctivo]
 G --> M
 V --> R[Report Generator + control K]
 R --> O
 O --> U
 D[Corpus congelado] --> DE[DataEngine]
 DE --> E
 DE --> N[Notebook analítico]
 O -. evidencia autorizada / agregada .-> N
```

Diagrama conceptual: el baseline también recupera evidencia y genera informe cuando falta TaskSpec o se piden aclaraciones; no indicar que esas ramas omiten necesariamente recuperación. El notebook no invoca el LLM ni el pipeline vivo en el recorrido obligatorio, ni recibe los casos reservados. Los seis roles son funcionales, no seis modelos independientes; el proxy auxiliar no es un séptimo razonador. Ver `src/pipeline.py`, `src/m01.py`, `src/m02_evidence.py`, `src/agents.py`, `src/validation.py` y A03. Mantener AutoGen 0.2 y CAMEL oficial sin migración.

## 2. Punto de entrada común

Firma existente: `run_pipeline(request: dict, *, config: dict | None = None) -> dict`. Para release, un adaptador de construcción de request y otro de persistencia compartidos por CLI/GUI. Los nombres de funciones nuevas son libres; no cambiar las firmas históricas. El request mínimo válido incorpora ID y texto; campos adicionales se obtienen del contrato A03 y fixture `tests/fixtures/m01_request.json`.

| Campo | Tipo/semántica | Construcción |
|---|---|---|
| `request_id` | str único | UUID seguro por intento, sin información personal; usar el mismo ID para config.run_id salvo razón documentada |
| `query` | str no vacío | texto natural original + respuestas a aclaraciones cuando existan; no introducir hechos inferidos |
| `career` | str o null | área declarada, desconocido null |
| `skills` | list[str] | habilidades declaradas, [] si no conoce |
| `months` | int positivo o null | número de meses, sin inventar; rechazar negativos, cero o texto inválido con mensaje comprensible |
| `budget` | numérico no negativo o null según contrato real | 0 es válido y distinto de null, moneda PEN indicada en UI; validar NaN/inf y tipos; confirmar semántica del validador antes de aceptar decimales |
| `hardware` | str o null | recursos declarados, no asumir GPU |
| `data_constraints` | list[str] | restricciones expresas; no confundir datos permitidos con datos disponibles |
| `data_access` | str o null | declaración de acceso; ejemplo «solo fuentes públicas; dataset aún no identificado», no equivale a acceso verificado |

Ejemplo ilustrativo, no resultado ni fixture del holdout:

```json
{"request_id":"DEMO_PUBLICO_UNICO","query":"Quiero formular una tesis sobre pruebas automatizadas de software. Aun no identifique un conjunto de datos; quiero evaluar fuentes publicas y alternativas factibles.","career":"Ingeniería de Sistemas","skills":["Python básico"],"months":4,"budget":0,"hardware":"Laptop sin GPU dedicada","data_constraints":["Solo datos de acceso público"],"data_access":"Dataset aún no identificado"}
```

No endurecer el contrato para obligar a contestar todo. Si el usuario escribe algo en el texto pero no en los campos, no convertir una inferencia del LLM en restricción autoritativa. Mostrar campos explícitos editables y sugerir al usuario completar si lo desea. Si el texto contradice un campo estructurado, solicitar confirmación local antes de llamar o permitir corrección; no sobrescribir silenciosamente. El TaskSpec copia `months,data_constraints,budget,hardware,data_access` del request, por eso la prueba debe confirmar `task.constraints` exactos (incluido cero). `career`/`skills` entran en la solicitud, no necesariamente en `task.constraints`. `retrieval_query=request.query` en baseline, no traducir ni enriquecer implícitamente; cualquier cambio semántico futuro exigiría decisión y reevaluación, no parte de este cierre.

## 3. Diagnóstico focalizado de TaskSpec

En código congelado `specify_task` (m01.py:336–382) construye backend oficial CAMEL sobre _Budget, pide cuatro claves, usa `json.loads(text)` y verifica tipos: `research_interest` y `scope` no vacíos, `unknowns` y `clarification_questions` listas de strings. Atrapa excepciones en `_capture_diagnostic` y devuelve None. Luego `run_pipeline` emite fallback `PARTIAL/task_spec_missing`. Esto explica el significado, no la causa específica de demo 195055.

Secuencia de investigación obligatoria:

1. Localizar `resultados/demo-20261201-194638.json`, `demo-20261201-195055.json`, trazas preservadas y script; abrir con UTF-8 y confirmar ID, `attempts`, `diagnostic` y etapa. `trace_CLI` puede haber sido sobreescrita; si no está la primera traza, registrar pérdida sin reconstruirla. La consola `Get-Content` de PowerShell 5.1 sin `-Encoding UTF8` puede mostrar mojibake; probar lectura explícita antes de editar.
2. Comparar `specify_task`, `_complete_with_backend`, `_completion_text`, `_capture_diagnostic`, `_Budget`, CLI y monolito con SHA congelado; inspeccionar el generador del monolito. Aislar si diferencia de distribución, respuesta vacía, formato inválido, validación, timeout, TLS o credencial. Si no se conservó respuesta raw, no inventar campo ni texto exacto. Usar solo diagnóstico redactado (etapa, tipo, estado HTTP, longitud/finish reason si está realmente accesible, nunca contenido privado o clave).
3. Reproducir con fixtures offline: JSON válido, faltante, tipos inválidos, vacío, prosa o JSON cercado si el proveedor lo produjo, error de red, timeout, 429. Registrar qué casos representan fallos observados y cuáles son hipótesis de regresión. No contar pruebas sintéticas como corridas reales.
4. Corregir únicamente una causa comprobada o una debilidad de robustez demostrada por test. Si se propone salida estructurada del TaskSpecifier, confirmar documentación compatible del endpoint, SDK y versión instalada; el baseline de auditoría ya utiliza `response_format` mediante `_Budget.create`, pero **no implica** que el camino CAMEL TaskSpecifier lo propague. Probar el cableado con transporte HTTP mock y verificar que pasa el esquema real y sigue utilizando CAMEL. Mantener validación local. No evadir la biblioteca, el presupuesto ni convertir texto inválido en propuesta inventada. Una extracción limitada de objeto/cercado, si se implementa, debe rechazar ambigüedad/objetos múltiples y conservar errores explícitos. No aceptar un fallback fijo de TaskSpec.
5. Si se necesita una prueba real de una hipótesis, solicitar a Alex una sola ejecución autorizada después de pruebas offline; no consumir cuota sin autorización. Si no se conoce causa, documentar lo que se pudo y no asegurar corrección total. Nunca registrar respuesta completa de usuario/LLM en Git.

## 4. Datos y modelo analítico (contrato no negociable)

`DataEngine(path: str)`, `corpus_stats()`, `retrieve(query, k=5)`, `topic_stats(query)`, `get_document(document_id)`. Baseline comprobado en `src/data_engine.py`:

- CSV UTF-8-sig, encabezado exacto `document_id,title,authors,year,document_type,institution,language,abstract,keywords,topic,doi,url,source,retrieved_at`. Validación no vacío, sin IDs duplicados, esenciales título/ID/tipo/URL/fuente, URL http(s), año de cuatro dígitos si declarado, tipos thesis/article/preprint/other. Strip por celda. No rellenar ausencias con datos imaginados.
- `TfidfVectorizer(lowercase=True, strip_accents='unicode', ngram_range=(1,2), norm='l2', sublinear_tf=True, dtype=np.float64)`; demás defaults de versión ratificada (usar `get_params()` para verificarlos; `smooth_idf=True`, `use_idf=True` esperados). Textos = title + abstract + keywords. Fit una vez sobre snapshot, query transform sin refit. Coseno, solo positivos, orden (-score, ID), top 5; vacío u OOV devuelve []; `topic_stats` cuenta TODAS las coincidencias positivas, no solo top5. El score léxico no mide pertinencia ni probabilidad. `get_document` devuelve copia o None.
- `build_evidence(engine, task, research_lines, grounding_hints)` produce `documents`, `statistics.corpus`, `statistics.topic`, `research_lines`, `grounding_hints`, `corpus_version`. Notebook debe demostrar el mismo ranking e identidad. La UI muestra estas salidas, no reconsulta otro motor ni añade fuentes inventadas.
- Herramientas autorizadas del analista: `retrieve`, `get_document`, `topic_stats`, `corpus_stats`; no ejecución de código arbitrario, búsqueda web ilimitada ni acceso a archivos arbitrarios. La recuperación principal es previa al diálogo; el analista puede usar herramientas autorizadas en el diálogo real. EDA de preparación es reproducible offline; si una visualización no fue producida por el agente en vivo, etiquetar como análisis determinista del corpus/estadísticas, no simular que el LLM la calculó.

## 5. RunResult y controles

| Salida | Uso permitido |
|---|---|
| `status` y `metrics.close_reason` | estado técnico y motivo, sin reinterpretar como nota académica |
| `task` / `task.clarification_questions` | mostrar alcance, desconocidos y preguntas si existe |
| `evidence.documents/statistics` | mostrar documentos reales, URLs, score y calidad corpus |
| `draft.alternatives` / `draft.selected` | listas reales; no crear una propuesta si selected es null |
| `validation`, `validation_initial`, `validation_final` | dictámenes y hallazgos existentes; comprobar contrato de versión, no convertir null en PASS |
| `role_exchanges`, `camel_turns`, `roles` | eventos/actividad reales; algunos solo se registran al cierre |
| `report` | Markdown existente, exportable como UTF-8; no reescribirlo como LLM |
| `metrics`, `attempts`, `diagnostic`, `limitations`, `trace_path` | recursos/errores y límites; tokens null = no informado |

`SUCCESS`: propuesta existente, siete campos bloqueantes (`question`, `objective`, `methodology`, `data_requirements`, `evaluation_metrics`, `plan`, `reference_ids`), validación final PASS, referencias autorizadas, evidencia pertinente y control K. No anular crítico determinista mediante auditor. `PARTIAL`: mostrar evidencia/propuesta parcial real o motivo de ausencia. `NEEDS_CLARIFICATION`: sin propuesta completa y preguntas reales. `FAILED`: error o falta de salida útil; no rellenar. Los estados de UI separados del estado del motor. No fabricar progreso en tiempo real: `_emit_trace` del baseline acumula eventos en lista; si no se implementa observer seguro y probado, usar indicador indeterminado durante y actividad real al terminar.

## 6. Ejecución segura y persistencia

Conservar límite de presupuesto global, endpoint y modelo de config; aplicar el contrato de operación de 10 (release posterior a V03). Compartir rate limiter de sesión si existe (`config.rate_limiter` en _Budget) o verificar mecanismo equivalente para inicios ≥5 s incluso entre solicitudes; una ejecución a la vez, no reintentos ilimitados; aplicar clasificación y caps más estrictos de 10 §4; comprobar que las capas SDK no añaden llamadas opacas. Distinguir presupuesto de motor de tiempo total de GUI/arranque; registrar ambos si se miden. TLS siempre activo. Si hay CA issue, usar CA confiables y documentar; nunca `verify=False`.

Crear cliente en memoria; no pasar API key como argumento CLI, URL o archivo. Cerrar/limpiar referencias al salir; no prometer borrado físico de RAM. Resultados locales por ID único en directorio ignorado (o fuera del repo) con JSON, Markdown y traza sin claves; usar escritura UTF-8 y no sobrescribir. Usar rutas resueltas a partir del paquete, no CWD. Exportar solo por acción del usuario, con aviso de que el informe puede contener su consulta. No publicar resultados privados. Si error inesperado no registrar excepción cruda que pueda contener secretos: filtrar y mostrar diagnóstico seguro.

## Límite de actores (aclaración v1.1)

El contrato `request → RunResult`, los roles internos de software y la rúbrica histórica se conservan. No añadir un actor docente ni un agente asesor/revisor de tesis: el profesor del curso es evaluador externo del proyecto y no participa en el pipeline. El aviso académico de GR007 se conserva como limitación del sistema; no implementa aprobación humana dentro de la aplicación. Los juicios humanos históricos de DEV/V03 son instrumentos experimentales del equipo, no usuarios nuevos.

## 7. Integración analítica verificable (v1.2)

Aplicar el contrato transversal 09. El `EvidencePack` no es un objeto de demostración aislado: verificar su llegada al payload real de ambos interlocutores, al validador determinista y al auditor semántico si corresponde. La pertenencia de citas al conjunto autorizado y la insuficiencia de evidencia son condiciones efectivas del flujo, no afirmaciones derivadas del score. El uso efectivo de `DataEngine` por el proxy en el preprocesamiento no implica que el agente analista haya ejecutado una herramienta opcional. Probar el camino por defecto sin inyección manual del motor en el request del estudiante, y la identidad del motor compartido en S1/S2 y en las herramientas. Conservar la lista de herramientas de solo lectura y los límites existentes. Consultar 09 para el hallazgo de líneas preliminares, su tratamiento y el ensayo negativo de integridad. No modificar la semántica de referencias para autorizar automáticamente nuevos IDs devueltos por herramientas. El notebook no reemplaza las pruebas de integración ni inicia otro motor de producto.

## 8. Adaptador operativo compartido (v1.3)

10_OPERACION_RIESGOS.md define implementación normativa de O01–O09/O12. GUI y CLI llaman al mismo adaptador de admisión y ejecución; nunca cliente construido por separado que eluda el control. Preservar `run_pipeline(request, *, config=...)` y los estados originales; añadir campos compatibles de telemetría si faltan. El adaptador valida sesión explícita (Free Tier y consentimiento declarados), host/modelo, capacidad local y exclusión de proceso, y pasa presupuesto único a `specify_task`, `run_dialogue`, auditoría y corrección; no hacer preflight mediante solicitudes de generación. El ledger local registra cada admisión antes de HTTP, no secretos; el uso local distingue reservas inciertas ante crash. La única puerta de transporte limita intento, volumen, tiempo y retry; tests prueban que no hay ruta de agente/SDK/GUI que la eluda. No cambiar funciones históricas si ya satisfacen pruebas; modificación en rama de release y registro del delta.

Inspeccionar `_Budget`, `_request_with_backoff`, `semantic_audit_diagnostic`, `run_pipeline` y wrapper antes de editar. Los hallazgos exactos del snapshot y tratamiento de 429/timeout/TLS/schema están en 10 §4; no asumir que todo sigue igual en monolito. No mezclar retries de protocolo y transporte, tokens conocidos y desconocidos, tiempo GUI y motor. El modo local reusa la recuperación sin cliente y devuelve solo evidencia, no TaskSpec ni propuesta artificial (10 §6). No cambiar A03, algoritmo, corpus, criterio SUCCESS ni evaluación V03.

## 9. Precisiones de ingeniería y seguridad v1.4 (R02–R05/R07/R11/R12/R14/R15/R18)

**Datos no confiables en fronteras.** La consulta, CSV/abstract, resultado de herramienta, respuesta de LLM y contenido de informe no tienen autoridad de configuración. El código conserva presupuesto, host, modelo, `request_id` y permisos; no admitir claves del modelo para sobrescribirlos. Construir y validar request antes de transporte: meses entero positivo o null (no bool ni fracciones), presupuesto numérico finito no negativo o null (0 válido), listas de cadenas acotadas, consulta Unicode no vacía, demás tipos según contrato ratificado. No inferir acceso a datos desde una palabra en la consulta. Si texto y restricción estructurada discrepan, mostrar la discrepancia al estudiante y permitir corregir antes de red; el valor estructurado explícito gobierna la validación. No implementar otro LLM para extraer campos. Conservar el texto original.

**TaskSpec y propuestas.** El parser del snapshot usa `json.loads(text)` y comprueba cuatro campos. Por defecto Python admite claves repetidas y constantes no JSON como NaN/Infinity; revisar también parser de propuesta/auditor. Limitar tamaño antes de parsear, exigir objeto único y schema/tipos estrictos, rechazar duplicados/constantes no finitas cuando podrían influir en un contrato. No exigir campos nuevos al proveedor; preservar estructura válida y fixtures históricos. No interpretar texto de instrucciones incrustado como configuración; si se tolera un bloque cercado, solo uno inequívoco y totalmente validado. Probar vacío, JSON parcial, duplicado, no finito, texto adicional ambiguo, valores booleanos en numéricos, HTTP 200 sin contenido, sin llamar al proveedor. Nunca sustituir respuesta inválida por propuesta fija. Reparación de formato existente es acotada y no debe rescatar una respuesta semánticamente falsa.

**Control K y un único resultado definitivo.** Hallazgo del snapshot `src/pipeline.py` L637–651/L1260–1315: la comprobación principal tiene fallback por regex de IDs ante excepción general, y el informe se genera con el estado preliminar antes de K. Si K degrada SUCCESS a PARTIAL, el texto ya generado puede conservar el estado previo. Verificar en monolito y reproducir por test. No usar un fallback más permisivo como PASS si la verificación principal no pudo completarse: distinguir `integrity_unavailable` de `unauthorized_reference`, impedir SUCCESS, conservar evidencia válida y advertencia. Aplicar una sola decisión final y renderizar el informe definitivo con ese estado/limitaciones/dictamen; si se regenera, verificar también el documento final antes de publicarlo; no introducir loop. En caso de fallo de render/control, producir diagnóstico seguro y un informe mínimo sin propuesta no verificada ni citas dudosas. Nunca publicar como propuesta validada el borrador rechazado por K. R07/R18 verifican control real, fallo del verificador, ID ajeno y consistencia de estado final entre UI/JSON/MD/traza (incluidas `run.end` y limitaciones). No cambiar las reglas científicas de SUCCESS para que se cumpla el test. Verificación de ID/URL sintáctica no es verificación del apoyo de cada afirmación ni accesibilidad actual; rotular así en la UI.

**Identidad, persistencia y errores.** El snapshot usa `trace_{request_id}.jsonl` con apertura `w`; no usar identificadores procedentes de usuario/LLM como rutas. Generar identificador seguro (UUID o equivalente) en adaptador local; crear directorio único bajo raíz resuelta; comprobar que paths no escapan, evitar sobrescritura y symlinks/reparse points inesperados. Persistir mediante temporal en mismo directorio y replace; no afirmar transacción global de tres archivos. Marcar completitud/manifiesto después de escrituras verificadas; si una falla, distinguir estado del motor y error de guardado. No escribir payload/headers, excepciones crudas o claves. `trace_path=None` por error no es traza aprobada. Report Generator local debe exponer la salida real, no producir otra llamada. R11 prueba dos corridas, ruta maliciosa sintética, escritura fallida y coherencia de artefactos. R14 prueba importación sin GUI, red ni requerir la existencia de CWD original; comparar módulos exportados sin ejecutar código al importar.

**Presupuesto temporal.** El límite 180 s es deadline lógico de admisión compartido (inicio antes de preparación) y control de no iniciar nuevas llamadas, no un SLA de tiempo de pared. Pasar remaining a transporte y contabilizar preparación/esperas; SDK puede tener timeouts por fase y un intento en vuelo puede terminar tarde. Registrar sobrepaso de pared y no admitir nuevo turno después del deadline; una respuesta tardía no se convierte en éxito artificial. No añadir kill de procesos ni arquitectura distribuida para garantizar un SLA que no pide el profesor. R12/O04 prueban reloj lento antes de TaskSpec, espera y respuesta tardía, además del cap 18. La GUI informa actividad y salida controlada, sin prometer cancelación instantánea. Ver 10 §11 para alcance operativo.
