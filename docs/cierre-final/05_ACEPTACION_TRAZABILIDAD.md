# 05 · Matriz de aceptación y trazabilidad

> **Ejecución v1.6 (Flash + MCP):** 69 IDs normativos, sin cambios de alcance. El índice v1.6 recupera filas literales por ID y comprueba cobertura; no sustituye pruebas, ni es una evaluación del producto. Cada microtarea registra resultados por ID en 08; la revisión final revalida solo requisitos afectados y las suites de regresión previstas. No convertir N/A en PASS ni aplicar evidencias históricas a una release nueva. La disponibilidad de MCP no es un criterio de aceptación; no convertir un resultado de herramienta en PASS.

Esta matriz es normativa para la nueva distribución. Los IDs identifican condiciones, no resultados; registrar PASS / FAIL / BLOCKED / PENDING / N/A con motivo en 08 (N/A solo si el contrato lo permite). Usar fixtures de pruebas ya existentes cuando sea posible. No requerir ejecutar holdout ni gastar cuota para tests offline. No es una instrucción para crear decenas de archivos de test: agrupar verificaciones pertinentes, reutilizar suite existente y demostrar cobertura. Los gates agrupan condiciones, no porcentajes de avance.

## R — Motor e integración

| ID | Prueba / entrada | Resultado esperado y evidencia |
|---|---|---|
| R01 | Comparar código y logs locales de demos | Identificar causa demostrable o incertidumbre de task_spec_missing; guardar diagnóstico redactado y referencia a código, sin reconstruir raw perdido |
| R02 | Request con meses=4, presupuesto=0, acceso, hardware, restricciones, habilidades | TaskSpec válido conserva campos declarados exactamente; test de entrada al backend y `task.constraints`; cero no se transforma en null |
| R03 | Campos omitidos, no sé y tipos inválidos | Null/lista vacía según contrato, sin valores inventados; invalid input no dispara red; texto libre válido no se bloquea por ausencia opcional |
| R04 | Respuesta TaskSpec válida e inválida (mal formada/tipos/vacía) | Válida aceptada, inválida diagnóstico y estado real sin propuesta; si se corrige parser, prueba regresión de causa y validación estricta Añadir casos duplicados, constantes no finitas, objetos múltiples y valores incorrectos; no rescatar ambiguo. |
| R05 | Transporte simulado timeout/TLS/429 y HTTP 200 inválido | Error distinguible de falta de evidencia, presupuesto/reintentos controlados, sin credencial en artefactos; TLS activo |
| R06 | TaskSpec pide aclaraciones | NEEDS_CLARIFICATION; no iniciar diálogo como si hubiera tarea definida; evidencia y reporte parcial según contrato |
| R07 | Propuesta con crítico determinista o referencias ajenas | Nunca SUCCESS por anulación LLM; control K y validación operan; no inventar cita ni propuesta Forzar excepción de K y rechazo real: nunca SUCCESS ni fallback permisivo; estado/limitaciones definitivos coinciden en JSON/MD/UI/traza. |
| R08 | Suite de regresión motor modular y monolítico nueva | Comandos y resultados reales por versión; si diferencia en número de tests justificar mapeo (104/132 históricos no son umbral mágico) |
| R09 | Misma entrada estructurada CLI/GUI y fixture backend | Misma construcción y pipeline, sin lógica analítica duplicada; paridad de resultado semántico excluyendo ID/tiempo/ruta |
| R10 | Cargar corpus y consultas de desarrollo fijas, vacía/OOV | Hash y ranking de snapshot, top positivo y orden estable; paridad IDs y scores con tolerancia declarada |
| R11 | Dos corridas de test consecutivas | IDs únicos y archivos independientes; JSON/MD/traza UTF-8; no sobreescritura ni corrupción Probar ID/ruta maliciosa sintética, fallo de escritura y manifest de completitud; no afirmar persistencia si falla. |
| R12 | Presupuesto de 18 llamadas, 180 s, dos sesiones, 3 pares + 1 correctivo | Pruebas del límite en reloj/transporte de test, contar intentos, no añadir reintentos GUI/SDK; reportar discrepancias reales Deadline desde inicio de pipeline; probar preparación lenta/retorno tardío, no nuevo HTTP tras deadline; no confundir timeout por fase con hard wall SLA. |
| R13 | Rate limit sesión con dos solicitudes consecutivas | Al menos 5 s entre inicios cuando aplica y máximo 12 RPM operativo; usar reloj simulado si disponible, no gastar cuota |
| R14 | Importación/arranque y exportación monolítica | Importación no inicia GUI ni API, main.py no importa src/ en paquete; generación repetible y pruebas de paridad sobre artefacto realmente entregado |

| R15 | Prueba integrada con transporte simulado real de AutoGen/CAMEL y consulta pública | El EvidencePack calculado con DataEngine real se transmite a ambos interlocutores y al auditor cuando aplica; el validador recibe los documentos/constraints correspondientes; resultado e informe trazables al mismo run ID. No basta parchear todo run_dialogue; verificar en frontera de transporte sin red y capturar solo campos sanitizados de fixture. Comprobar Grounding Agent AutoGen en canal real (09 §10) si brecha persiste, sin nueva llamada LLM; comprobar hints preventivos/correctivos, no solo etiquetas. |
| R16 | Camino normal sin `config.data_engine` inyectado por el test | El motor de la corrida llega a S1/S2 y a la herramienta autorizada cuando es solicitada; comprobar identidad, llamada real de solo lectura y rechazo de herramienta ajena, sin llamadas LLM extra ni ampliar whitelist. Validar argumento/longitud, varios tool_request y resultado auxiliar; caso indirecto en metadata temporal, no ampliar citas. |
| R17 | Inventario preliminar `research_lines.csv` y paquete de evidencia | Comprobar si release lo utiliza; validar procedencia/esquema/estatus, transmitir contexto preliminar separado si está autorizado y disponible. Si falta/no está autorizado, registrar ausencia; nunca atribuir reconocimiento oficial ni usar line_id como document_id. Histórico conserva su comportamiento. |
| R18 | Controles reales, contraste de evidencia y citas | Con fixtures reproducibles y sin red, modificar solo evidencia/cita autorizada o retirar evidencia; el validador/control K reales rechazan cita ajena o evidencian insuficiencia según contrato, sin crear SUCCESS falso. Comprobar que auditoría no puede borrar crítico determinista. No inferir causalidad sobre calidad LLM. Distinguir evidencia de transferencia, efecto de controles y calidad científica no medida; prueba de excepción K y cierre CAMEL prematuro/rol incorrecto/repetido. |

## U — UX

| ID | Prueba / entrada | Resultado esperado y evidencia |
|---|---|---|
| U01 | Lanzar .bat desde Explorer y desde CWD ajeno | Abre producto con intérprete correcto o diagnóstico accionable; no obliga a escribir PowerShell cada vez |
| U02 | Inicio sin clave, introducir clave sintética en test | Campo enmascarado, no persiste ni aparece en logs/comandos; modo real exige credencial y acción del usuario |
| U03 | Idea amplia y contexto opcional | Se puede escribir libremente, no se obliga a rellenar todas las casillas; se respeta «desconocido» |
| U04 | Presupuesto 0, caracteres españoles, plazo y habilidades | Entrada validada, valores exactos en request; consulta preservada |
| U05 | Worker lento simulado | Ventana responde, doble ejecución bloqueada, no se muestran porcentajes/turnos inventados, se reactivan controles al terminar Probar cierre de ventana durante trabajo y callbacks en hilo UI; no cancelación falsa. |
| U06 | NEEDS_CLARIFICATION con dos preguntas reales de fixture | Preguntas se renderizan; nueva solicitud conserva contexto y respuestas, nuevo ID, solo tras clic; sin fingir reanudación de sesión |
| U07 | SUCCESS y PARTIAL con propuesta (fixtures contractuales) | Campos y limitaciones visibles; exportación de informe real; no presentar PASS como aprobación académica |
| U08 | PARTIAL sin selected o FAILED | No muestra propuesta prefabricada; evidencia parcial, diagnóstico/motivo y opción recuperar entrada |
| U09 | EvidencePack con abstract ausente, score y stats | Etiquetas claras, IDs/URLs correctos; sin convertir score en confianza ni afirmar pertinencia por similitud |
| U10 | Validación vacía/CRITICAL y eventos 0 sesiones | Mostrar «no ejecutada»/crítico/actividad real; no asignar estados a roles inexistentes |
| U11 | Exportar MD y abrir resultados | UTF-8, ruta controlada, archivos independientes; sin clave; sin abrir enlaces no http(s) de salida LLM Texto no ejecutable, links solo de evidencia por clic, fallo de guardado visible y confirmación de sobreescritura. |
| U12 | Uso manual: redimensionar, teclado, scroll, nueva consulta y error | Controles accesibles y legibles; conservar entrada, no reusar resultados erróneos ni duplicar llamadas; registrar captura redactada o checklist de inspección |

| U13 | Resultado con documentos recuperados, propuesta y citas; resultado sin propuesta | Mostrar distinción recuperado/citado, estadísticas y faltantes con denominador, condiciones de evidencia, procedencia preliminar cuando exista; sin inventar referencias ni otro análisis/ranking, mismo run ID. |

## N — Notebook y analítica

| ID | Prueba / entrada | Resultado esperado y evidencia |
|---|---|---|
| N01 | Archivo ipynb real | nbformat válido, títulos y celdas de código, 29 bloques conceptuales NB00–28 cubiertos; no plantilla sin implementación |
| N02 | Inicio desde entorno limpio | Instrucciones de CPU, carga bundle o fuente fija, dependencias analíticas; sin ruta Windows fija ni API key |
| N03 | Corpus y provenance | Hash exacto, 119 registros y 14 campos; manifiesto y licencias declaradas; ausencia raw honesta |
| N04 | EDA y preparación | Reproduce recuentos, faltantes y gráficas a partir de datos; no imputación inventada ni gráficos pegados; remitir a VIS01–07 y N13–N16 |
| N05 | Modelo real | Mismo DataEngine, params, matriz dispersa, vocabulario y pesos verificables; no reentrenar LLM ni cambiar ranking |
| N06 | Consulta editable | Top-5 y estadísticas cambian con query; casos vacía/OOV correctos; score con explicación |
| N07 | Paridad | IDs ordenados idénticos en consultas fijas y scores comparables con tolerancia justificada; diferencias de entorno registradas IDs exactos en queries fijas, tolerancia float64 propuesta atol=1e-10/rtol=1e-8; justificar antes de evaluar, no relajar para esconder diferencias. |
| N08 | Seam EvidencePack | Ejemplo ejecutable del paquete real y mapa de agentes; sin fingir una conversación o llamar al LLM |
| N09 | P@5 DEV | Recalcula con etiquetas disponibles, usa denominador y método correcto; no fusiona criterios ni inventa juicios No imputar etiquetas ausentes ni calcular P@5 para consulta sin juicios; separar local/ampliada y n=3. |
| N10 | DEV01/V03 | Tablas/gráficos desde fuentes autorizadas; suma 8/8, 2 TLS, CA post-freeze, B interrumpida, faltantes y no evaluación humana; no concluir superioridad Sin datos individuales no dibujar distribuciones/contrastes pareados ni significancias; n por brazo, no repeticiones. |
| N11 | Seis fases CRISP-ML(Q) | Objetivo, método, entrada/salida, riesgo, QA, evidencia y límite por fase; despliegue/monitoreo honestos |
| N12 | Run All local y remoto | Ejecutar notebook desde cero local, sin excepciones ocultas; luego Colab real. Guardar comandos, versiones y resultados; distinguir PENDIENTE_COLAB de PASS local Kernel limpio, segunda ejecución idempotente, segunda consulta y vacío/OOV, registrar versión y verificación Colab real. |
| N13 | Cobertura visual justificada | Matriz VIS01–18 de 04 completa, cada grupo aplicable generado por código desde fuentes autorizadas, paneles legibles con unidad/denominador y controles; los condicionados sin datos documentan causa y evidencia disponible; no contar figuras de relleno |
| N14 | Interpretación de resultados | Cada figura/panel y tabla analítica relevante incluye pregunta, método, lectura cuantificada, interpretación para el proyecto, límite y decisión; cifras coinciden con outputs. Textos dependientes de consulta se actualizan al cambiarla, sin LLM. |
| N15 | Continuidad metodológica | Seis fases con handoffs verificables de 04: entradas/salidas, riesgo, criterio QA, evidencia, estado y decisión que justifica el siguiente paso; distinción entre decisión histórica y propuesta futura; no presentar CRISP como lista de nombres |
| N16 | Auditoría académica y visual | Revisar notebook ejecutado y salidas reales (HTML/visor/equivalente), legibilidad y consistencia entre código, cifras, gráficos y explicaciones; conservar evidencia; destinatario profesor del curso, nunca usuario/asesor de tesis; no crear roles o pantallas docentes. |

| N17 | NB18/VIS17: demostración integrada, no solo mapa | Reproduce paquete real y ejecuta control determinista positivo/negativo con código de release identificado; inspecciona evidencia de frontera R15–R18. Identidad y resultado verificables, sin LLM vivo, sin prueba simulada presentada como producción. Demostrar controles reales y recepción; no inferir efecto causal en calidad LLM ni simular diálogo como evidencia viva. |
| N18 | NB26: identidad de código, corpus y evidencia histórica/nueva | Manifiesto de integración 09 y paridad, relación con G2 real si autorizado/disponible; si pendiente, decirlo y no inventar traza. Diferenciar analítica, transmisión, control e impacto no medido sobre calidad. |

## D — Distribución

| ID | Prueba | Resultado esperado |
|---|---|---|
| D01 | Paquete técnico nuevo | main.py único de runtime con comentarios por fases y sin imports src/, launcher y datos; sin depender de ruta personal |
| D02 | Instalación limpia Python compatible | `uv pip check --python ...` o `python -m pip check` según entorno, imports reales; app y deps notebook separados; no depender de pip ausente en venv uv |
| D03 | README del estudiante y guía de reproducción académica | Doble clic tras instalación, clave segura, CLI, notebook Colab, modelado/evaluación, límites y troubleshooting |
| D04 | Manifest SHA-256 | Archivos permitidos enumerados, hashes verificables, versión de base/release, fuentes de V03, exclusiones; no incluir venv ni holdout Manifest sin auto-hash, fuente confiable, ZIP allowlist/rutas/duplicados/tamaño; comprobar bytes al extraer. |
| D05 | Seguridad y privacidad | Inspección de lista de archivos y escaneo de secretos sin mostrar coincidencias; no API keys ni datos reservados ni checkpoints; no modificar paper/slides Revisión de exclusiones y dependencias; escaneo si disponible, no declarar libre de CVEs sin prueba. |
| D06 | E01/E04 y PR | Estado real con evidencia, protección de rama respetada, #31 no tratado como fusionado si no lo está; pendientes humanos/Colab/segunda máquina explícitos |

## O — Operación S/0 y riesgos (v1.3; contrato 10)

| ID | Prueba / entrada | Resultado esperado y evidencia |
|---|---|---|
| O01 | Configuración sin Free Tier confirmado o consentimiento; sesión válida simulada; sin campos numéricos | Sin HTTP en condiciones inválidas. Solo clave, Free Tier y consentimiento; los límites se gestionan internamente. No afirmar billing/cuota comprobados automáticamente ni abrir plan pago. |
| O02 | Canario sintético en GUI/CLI/error/resultado/exportación; consulta no consentida | Clave enmascarada, no argv/config/ledger/artefactos ni texto plano; si se recuerda, solo mediante almacén seguro del SO (DPAPI) y borrable; TLS activo, error sanitizado; sin envío no consentido; aviso de Free Tier y datos sensibles, opción local. Verificar todos los logs/exports sin imprimir canario. |
| O03 | Reloj/transporte simulado, 19.º intento, dos procesos GUI/CLI, reinicio, ledger corrupto, cambio de clave y caída antes de HTTP | Cap 18/run y 36/24 h compartido; admisión automática con presupuesto `min(18, L)` si `L>=3`, sin autorización numérica por sesión; descontar intentos antes de envío; varias investigaciones consecutivas; no reset ni carrera, reserva incierta distinguible; fallo cerrado si no puede contabilizar. |
| O04 | Cadencia y deadline simulados con RPM reducida, espera por limitador, intento que retorna tarde | Máximo min(12,RPM), separación max(5,60/RPM), ventana 60 s, ningún inicio tras deadline; 2 sesiones/3+1 pares y 180 s conservados, no esconder sobrepaso ni afirmar interrupción instantánea. No iniciar HTTP tras deadline desde inicio de pipeline; registrar sobrepaso en vuelo sin promesa de hard kill. |
| O05 | 429 corta con señal fiable, 429 desconocida/RPD, timeout, 503, TLS, 401/403/400/404, HTTP 200 inválido | Matriz 10 §4: max 1 retry lógico/2 por run de transporte cuando permitido, sin SDK/GUI duplicado; backoff seguro y respetar presupuesto; no retry de cuota incierta, TLS, credencial o formato; conservar diagnóstico y evidencia. |
| O06 | Intento timeout seguido de HTTP 200; usage parcial, respuesta inválida, rechazo previo al envío | Distinguir intentos reales, reservas locales, peticiones lógicas/retry, errores API/formato, tokens conocidos/desconocidos, input/output solo si reportados; no falsos ceros ni saldo/factura ficticia; no cambiar histórico. Separar uso conocido, faltantes, transporte y reparaciones de formato; no deducir factura ni TPM exacto. |
| O07 | Payloads reales serializados con fixtures DEV y correctivo, consulta/cuerpo/ventana excedidos | 16 KiB consulta, 64 KiB cuerpo, proxy bytes/min de 10, espera/cierre seguro sin truncar; fixtures pasan con límites históricos o bloqueo explícito y decisión; no enviar corpus entero/figuras ni usar countTokens por turno. Proxy de bytes es volumen, no tokens; medir serialización UTF-8 real, no ajustar ranking ni truncar silenciosamente. |
| O08 | App sin clave/sin red, query normal y OOV, resultado parcial previo | Botón local y CLI equivalente (según flags reales) recuperan mismos IDs/scores y estadísticas sin cliente ni solicitudes; `selected=null`, sin sesiones ni dictamen, exportación etiquetada; conserva consulta y resultado anterior. |
| O09 | Intento de cambio de modelo/host por config no autorizada, herramienta no permitida, arranque y exportación | Modelo/host allowlist ratificado; TLS; no fallback a otro servicio/clave, no red innecesaria ni servicios cobrables; herramientas Python permitidas y sin código arbitrario. Host/redirect/secret boundary y tool/metadata adversarial controlados; no afirmar inmunidad. |
| O10 | Prueba UX de sesión válida, reabierta, sin cupo, 429/clave/TLS, local y nueva aclaración | Mensajes claros y acción siguiente; configuración única persistente (clave opcional en almacén seguro); límites internos; muestra actividad real y consumo local, no cuota oficial; no duplica llamadas ni exige RPM/TPM/margen. |
| O11 | Gate vivo único autorizado por Alex, preflight de cuenta real y prueba posterior a G1 | Registro redactado de proyecto Free Tier comprobado por el usuario y límites vigentes; configuración única (Free Tier + consentimiento), no credencial. Un run real con presupuesto local automático `min(18,L)`; diagnóstico y, si procede, una nueva prueba autorizada. Si no disponible, G2 pendiente; evidencia grabada etiquetada. |
| O12 | Config/modelo histórico y release, propuesta de migración hipotética, regresiones | Hashes V03/corpus conservados, no llamada al candidato, cambio de política/versionado documentado; no introducir nuevo LLM/deps sin decisión. Protocolo de migración 10 §9 y pruebas de compatibilidad cuando se autorice. Lock/ledger estable, crash conserva intentos inciertos, revisión de dependencias y release separada; sin infraestructura adicional. |
| O13 | Notebook ejecutado NB24–28/VIS16/18 + demostración local integrada | Métricas históricas recalculadas cuando accesibles, faltantes y escenarios aritméticos separados, interpretación/decisión/QA y evidencia de OP; sin claves/ledger real/LLM. No inferir costo ni cuota. Run All local/Colab conforme a N12. |
| O14 | Revisión matriz OP01–22 y paquete/manual final | Estado, evidencia, propietario, riesgo residual y acción concreta para cada riesgo; README/runbook/manifest y G1–G4 coherentes. No secretos, ledger, facturación, nuevas dependencias no justificadas ni afirmar riesgo cero. |

O01–O09/O12 son pruebas offline de G1 (el estado real de cuenta se confirma en O11); O10 es UX offline G1; O11 depende de Alex y G2; O13 de G3; O14 de G4. Agrupar tests, no 14 suites ni 14 llamadas. Las 55 condiciones previas permanecen; 69 en total. Si una condición histórica y 10 discrepan en política de retry de release, aplicar 10 y preservar el dato histórico sin recalcularlo.

## Gates técnicos y de aceptación académica del equipo

| Gate | Demostración | Condición de aceptación |
|---|---|---|
| G0 | Inventario y preservación | Identidad de código/corpus/fuentes, separación experimental-release; sin pérdida de local |
| G1 | Offline completo | R01–18, U01–13 y O01–O10/O12 comprobados según pertinencia; cualquier fallo bloqueante pendiente |
| G2 | Demo autorizada GUI con API de Alex | Preflight y reserva O11, TaskSpec utilizable, 1+ sesiones reales, propuesta sustantiva y dictamen registrado, informe íntegro; SUCCESS no obligatorio; PARTIAL con propuesta y validación es aceptable. Si causa legítima impide propuesta, no afirmar que se demostró flujo integral. Una ejecución adicional solo con nueva autorización tras diagnóstico |
| G3 | Colab | N01–N18, O13 y ejecución real remota con hash, EDA, modelo y evaluación, sin LLM; cambiar consulta, comprobar gráficos e interpretaciones actualizadas y trazabilidad de fases. El profesor del curso evalúa el artefacto, no opera el producto. Si no hay acceso, notebook se entrega pero gate PENDIENTE_COLAB, Alex confirma con evidencia |
| G4 | Release | D01–06, O14, informe de pruebas y manifest. G2/G3 pendientes → candidato con bloqueos, no aceptación completa. No confundir paquete técnico con entrega académica ya enviada |

## Trazabilidad con PC4.pdf

| Requisito | Fuente / página | Evidencia nueva o histórica a mostrar |
|---|---|---|
| Tema Grupo 4, fuentes tesis/líneas/artículos | p.2 | alcance, corpus, consulta y propuesta; no confundir categorías con líneas oficiales |
| ≥5 agentes; seis roles descritos | pp.3–5 | código y trazas, actividad por rol; no contar proxy como razonador; R06–08/G2 |
| Data Analyst con limpieza, EDA, métricas, visualización | pp.3–4 | notebook NB05–18 y NB20–24; herramientas deterministas, transmisión comprobada R15–R18/N17–N18 y evidencia consumida por analista; no afirmar que LLM produjo figuras offline |
| AutoGen y CAMEL | pp.5–6 | código ratificado, tests específicos, rol/alternancia/terminación/grounding; G2 |
| Python/pandas/NumPy/visualizaciones/LLM | p.6 | dependencias comprobadas de cada artefacto, NB y app; no inventar modelo predictivo |
| main.py único comentado | p.8 | D01/R14, monolito nuevo y guía de ejecución; soporte de sustentación académica separado |
| README con modelado y evaluación + requirements | p.8 | D02–03, reproducibilidad y metodología |
| CRISP-ML(Q) si amerita | p.8 | N11, N13–N16 y matriz QA completa; no afirmar producción longitudinal |
| Notebook Colab y UX | solicitud del profesor del curso comunicada por Alex (Colab), decisión Alex (UX) | G2/G3 y 03/04; no atribuir explícitamente al PDF |
| Paper/presentación | pp.7–8 | fuera de misión; no modificar, registrar incumplimiento formal si conocido sin declararlo resuelto |

Los nuevos criterios de v1.2 se verifican conforme a 09. Reutilizar tests y fixtures; no exigir siete programas de pruebas nuevos, ni realizar siete corridas reales. La cobertura de integración no reemplaza G2 ni G3. La evidencia de P@5, validación determinista y estados operativos responde preguntas distintas; no presentar un resultado como sustituto de los demás.

## Regla de aceptación v1.4: evidencia proporcional

La matriz conserva 69 IDs, no 69 suites, tareas o documentos. Un test integrado puede cubrir varios criterios si prueba cada condición; una captura no sustituye el test. Agrupar R01–R08 en diagnóstico/contrato; R09–R18 en integración, seguridad e integridad; O01–O12 en transporte/admisión; U01–U13 en revisión funcional; N01–N18/O13 en notebook; D/O14 en empaquetado. Registrar `PASS`, `FAIL`, `BLOCKED`, `PENDING` o `N/A` solo cuando cláusula condicional lo permita, con evidencia, versión y fecha. No cambiar criterios para aprobar; no omitir controles de Grounding AutoGen por etiqueta ni marcar G2 con fixtures. R15/R18 comprueban la exigencia de PC4 de Grounding (AutoGen) en el camino real con función determinista o bloqueo documentado; no afirmar que todos los roles sean agentes LLM. G2 requiere propuesta sustantiva y validación real, no solo diálogo; G3 requiere Colab real. Un hallazgo metodológico negativo es evidencia válida, pero un gate de integración no puede aprobarse por una excepción. Ver 11 para auditoría de diseño, no otro gate.


## Evidencia UI v1.7 (8-dic-2026)

- **U/O ejecutados con la app real:** scripts/ui_review.py lanzó la ventana y capturó 14 pantallas en 
esults/qa/ui/ (inicio, configuración, procesamiento, antecedentes local, gráfico léxico, resultado completo con fixture declarado, propuesta, validación, actividad, actividad real offline, parcial/aclaración, error/recuperación, segunda investigación y reapertura persistida). No son mockups.
- **O10/UX:** acción principal única («Analizar mi idea»), secundaria clara, contexto opcional plegado, estados de error con recuperación, sin códigos internos ni RPM/TPM/margen en la UI principal, y exportación del resultado visible.
- **Seguridad de clave:** prueba real de ida y vuelta DPAPI (no omitida) y reapertura con clave protegida; la clave nunca se escribe en texto plano.
- **Analítica:** las barras y la cobertura se calculan desde el EvidencePack del run visible y se rotulan como similitud TF-IDF, no probabilidad ni calidad; la actividad usa eventos reales del pipeline.
- **G3 reconciliado:** notebook de090bc2… y bundle 13dfd6da… sin cambios; los módulos analíticos del bundle son byte-idénticos al repo y solo difieren transporte/admisión y un observador de traza aditivo. La corrida Colab (26 celdas, 16 figuras, 4/4 pruebas) se conserva sin repetirla.
- **Límite:** G2 vivo, G3 Colab remoto reconciliado y la revisión visual humana final siguen pendientes; G4 quedó pendiente en esa revisión (formalizado después; ver sección G4).

## Evidencia del cierre G2 v1.8 (8-dic-2026)

- **Run real auditado:** `b8a2418b803e42a4a619f9881d0d5d4e` (PARTIAL/REVISE) con 10 intentos, 2 sesiones, 39 925 tokens, 17 eventos y control K PASS; se conserva sin modificar y se usa como fixture etiquetado.
- **Restricciones:** DEV01 normaliza 4 meses, S/0 y datos públicos; `plan_within_months` deja de ser null. Conflictos formulario/texto se reportan como WARNING.
- **Evidencia:** 0/5 documentos con resumen se comunica como advertencia determinista y limitación; no se atribuyen métodos ni conclusiones a contenido no inspeccionado.
- **Grounding:** los hallazgos iniciales (incluido `DATA_AVAILABILITY_RISK`) se transfieren a S2 con sus acciones; el estado sigue REVISE/PARTIAL.
- **UI:** resumen propuesta/viabilidad/riesgos/acciones, telemetría en Actividad, propuesta por secciones, alternativas, cronograma y referencias en tablas, informe legible y validación en español.
- **Límite:** G2 favorable como demostración funcional de v1.7; G4 quedó pendiente en esa revisión (formalizado después); sin merge en esa etapa.

## Cierre definitivo v1.8 — run a2b015b9

- **Run auditado:** `a2b015b9eb404e5f9d1236cae2a74165` (PARTIAL/REVISE, 42.672 s, 6 intentos, 27 829 tokens, 4 turnos, 14 eventos, `call_limit`). Se conserva sin modificar como fixture `tests/fixtures/g2_run_v18/`.
- **IDs:** un `L...` en `reference_ids` ya no se reporta como `REF_UNKNOWN`; se clasifica como línea (`LINE_ID_AS_REFERENCE`), se muestra aparte y no sustituye una referencia. Un `D...` desconocido sigue siendo CRITICAL. El control K verifica documentos y líneas con alcance explícito.
- **S2:** al no concluir, los hallazgos semánticos iniciales se conservan como pendientes (`SEMANTIC_REVIEW_PENDING`), con estado REVISE; no se declaran resueltos.
- **Límite:** G2 favorable como demostración funcional; G4 quedó pendiente en esa revisión (formalizado después); sin merge en esa etapa.

## G4 — Aceptación formal del prototipo (8-dic-2026)

G4 queda **ACEPTADO como prototipo académico verificable**, con límites científicos explícitos: G2 se conserva PARTIAL/REVISE en los runs `b8a2418b…` y `a2b015b9…`; el segundo no concluyó S2 y mantiene hallazgos semánticos pendientes; la evidencia recuperada no tiene resumen inspeccionable; el control K valida IDs, no contenido ni pertinencia. No se declara aprobación de tesis, superioridad multiagente, cuota garantizada ni envío al docente.

La trazabilidad distingue snapshot experimental (`30a0c91…`), código fuente final (`4e55dc2`) y distribución monolítica (`4dff6e9d…`); las mejoras posteriores no se atribuyen a V03. La integración del PR #32 fue autorizada por Alex.
