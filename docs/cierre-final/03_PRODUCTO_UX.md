# 03 · Especificación funcional y UX de ThesisAgent AI

> **Ejecución v1.6 (Flash + MCP):** Implementar una trayectoria vertical antes del refinamiento visual: entrada → adaptador → modo local → resultado; luego completar live, aclaraciones, exportación, estados y errores con fixtures. No aumentar alcance ni habilitar llamadas de Gemini para comprobar UI. Consultar las secciones en orden de CF-04; ninguna maqueta constituye evidencia. Verificar APIs Tkinter con versión local y documentación; no usar MCP durante ejecución del estudiante.

## 1. Usuario objetivo, necesidades y alcance

**Único usuario objetivo del producto:** estudiante que tiene interés, problema o tema de tesis en distintos grados de definición; puede desconocer datos, metodología, tiempo o recursos. No necesita saber qué es un LLM, TF-IDF o un agente. El estudiante introduce su propia credencial de Gemini para usar el producto localmente; Alex mantiene y prueba la distribución como integrante del equipo, no como rol adicional de la aplicación. **Fuera del límite funcional del producto:** el profesor de Analítica de Datos que califica la PC4. No existe perfil docente, asesor, revisor de tesis, administrador de tesis ni flujo de aprobación. El notebook es una evidencia académica independiente que el equipo utiliza para demostrar su analítica ante el profesor del curso. El aviso de revisión humana externa es una limitación científica y no un caso de uso ni un requisito de acceso.

Objetivo de usabilidad: tras instalación inicial, abrir con doble clic, configurar una sola vez la sesión viva (si la quiere usar) e ingresar clave enmascarada, formular una consulta, complementar solo lo necesario y obtener un resultado legible y exportable. No exigir conocimientos de terminal. No garantizar una propuesta completa para toda consulta. No utilizar un chatbot libre desconectado del pipeline ni un formulario con preguntas preestablecidas que suplante TaskSpecifier.

La GUI es una capa de presentación sobre `run_pipeline` y la recuperación local compartida, no un nuevo agente. Diseñar con Tkinter/ttk, verificado en CPython ratificado; usar widgets estándar, estilos sobrios, contraste suficiente, tamaños legibles, barra de scroll, redimensionamiento, navegación por teclado y etiquetas claras. No depender de iconos externos ni imágenes pesadas. No exigir GPU ni servidor. Si la biblioteca no está instalada, resolver entorno o documentar bloqueo y fallback en 00. No reducir el alcance funcional por perseguir una apariencia espectacular.

## 2. Recorrido principal y estados de pantalla

```mermaid
stateDiagram-v2
 [*] --> Entrada
 Entrada --> Configuracion: requiere modo vivo y preflight
 Entrada --> Antecedentes: explorar sin LLM
 Antecedentes --> Entrada: editar o configurar vivo
 Configuracion --> Entrada: configuracion y clave en memoria
 Entrada --> Analizando: solicitud valida y usuario autoriza
 Analizando --> Aclaraciones: NEEDS_CLARIFICATION
 Analizando --> Resultado: SUCCESS o PARTIAL
 Analizando --> Error: FAILED o excepcion segura
 Aclaraciones --> Analizando: complementar y ejecutar nuevo intento
 Aclaraciones --> Entrada: editar
 Resultado --> Entrada: nueva idea o revisar
 Error --> Entrada: corregir configuracion o consulta
 Error --> Antecedentes: eleccion local del usuario
```

Este estado de presentación no reemplaza `RunResult.status`. Al terminar la ejecución, habilitar opciones de acción según datos realmente disponibles. Si un error técnico está dentro de PARTIAL, se puede mostrar en Resultado con banner y diagnóstico; no cambiar el estado retornado. Eliminar dobles clics que disparen llamadas duplicadas. Conservar entrada previa al volver de un error. Mientras hay un worker activo, no permitir nuevas ejecuciones ni cambio de cliente. Al cerrar ventana durante ejecución, ofrecer esperar o salida controlada si se ha implementado y probado; no pretender cancelación instantánea ni finalizar ocultando llamadas en curso.

## 3. Diseño de pantallas (wireframes textuales normativos, no estética obligatoria)

### S1 · Investigación

```
ThesisAgent AI                                    Configuración [⚙]
Asistente de formulación de propuestas de tesis
¿Qué te gustaría investigar?
[ Campo libre multilínea con scroll                         ]
[                                                          ]
Contexto opcional                       (no es un examen)
Carrera/área [ Ingeniería de Sistemas / Otro / Sin definir ]
Plazo meses  [   ]        Presupuesto S/ [   ]
Acceso a datos [ Por determinar / Públicos / Con permiso / Sin permiso / Otro ]
[Detalle opcional: fuente, restricciones o disponibilidad declarada]
▸ Habilidades y recursos (opcional, desplegable)
[ Analizar mi idea con IA ]   [ Explorar antecedentes sin IA generativa ]
Corpus acotado a IA, analítica de datos e ingeniería de software.
Asistencia preliminar: requiere revisión académica humana externa.
```

- Solo la consulta no vacía es obligatoria para enviar; credencial requerida para modo vivo. Carrera, tiempo, presupuesto, datos, recursos y habilidades opcionales. Permitir desconocido explícito. Los placeholders no se envían como datos. Un selector simple no confirma existencia/permiso de dataset. Textos personalizados deben preservarse. Mapear todos los campos al request según 02; no elegir automáticamente carrera, tiempo o modelo de tesis a partir de la consulta.
- La configuración de proveedor es un panel pequeño o diálogo separado: campo enmascarado, modelo ratificado solo lectura, enlace AI Studio, confirmación Free Tier y privacidad según 10 §2. Nunca pedirlos de nuevo en cada consulta mientras la sesión siga válida. La app gestiona internamente presupuesto, ventana local, pacing y reintentos; no se piden RPM, TPM, margen ni autorización de intentos. La configuración no sensible se conserva entre reinicios; la clave se mantiene en memoria durante la sesión salvo que el estudiante elija recordarla con el almacén seguro del sistema (Windows DPAPI), con opción de eliminarla. Si no hay capacidad local, se mantiene el modo local. No exigir test de conexión adicional: la primera ejecución confirma o devuelve error. No enviar nada sin pulsar analizar con consentimiento y admisión válidos. La exploración local no inicia cliente ni consume intentos. Limpiar el widget de la clave una vez transferida al cliente/estado de sesión; nunca escribirla en texto plano. Botón cambiar/eliminar clave habilitado solo si no hay ejecución.
- Ejemplos opcionales y claramente etiquetados de desarrollo; se cargan en el editor, no se ejecutan ni muestran resultados precargados. No codificar respuestas especiales para DEV01, los temas de tráfico ni nombres de usuarios.

### S2 · Análisis en curso

```
Analizando tu idea…                    [ actividad indeterminada ]
Se está ejecutando el sistema de formulación. No inicies otra consulta.
[ Mostrar actividad disponible ]
```

- Worker único en thread separado, sin tocar widgets; `queue.Queue` + `root.after()` en hilo GUI para mensajes, resultado y errores seguros. Capturar snapshot de entrada antes de arrancar; no mutar request durante el proceso. Usar try/finally para reactivar UI y cerrar recursos. No bloquear el event loop. El motor congelado acumula trazas en memoria y varios eventos se conocen al final: si no existe observer probado, mostrar solo estado real «Analizando» y tiempo transcurrido de UI, no barra porcentual inventada, no animación que parezca conversación. Si se implementa callback opcional, no debe afectar salida/orden ni provocar más llamadas; probar con fixtures y exception isolation.
- No mostrar token streams ficticios. Al concluir, carga las salidas reales. Si hubo timeout/429/TLS, mensajes accionables sin recomendar desactivar TLS. No añadir reintentos automáticos en GUI sobre los internos. Aplicar mensajes y acciones de 10 §4; nunca afirmar cancelación instantánea.

### S3 · Aclaraciones (solo con preguntas reales)

```
Necesitamos precisar algunos detalles
[ Alcance entendido por el sistema ]
Pregunta 1 (obtenida de task.clarification_questions)
[ Tu respuesta, o «Aún no lo sé»                            ]
… (n preguntas reales, con scroll)
[ Revisar contexto ]  [ Complementar y analizar ]
```

- Renderizar todas las preguntas útiles reales, no fijar un número ni inventar otras. Si `task`/preguntas faltan, mostrar diagnóstico y opción editar; no fingir diálogo. Permitir expresar desconocimiento y conservar respuestas. Al pulsar complementar, crear nuevo request ID, mantener original y contexto estructurado (editable), anexar las preguntas/respuestas identificadas como declaraciones del usuario, y vincular intento padre localmente; **nueva ejecución**, no continuación de sesión CAMEL; consume su propio presupuesto y requiere admisión de 10, nunca retry automático. No afirmar memoria conversacional de largo plazo. No iniciar otro análisis automáticamente ni borrar informes anteriores. Si se repite pregunta, explicar que sigue sin resolverse y ofrecer revisión de información, no forzar SUCCESS. `PARTIAL / task_spec_missing` no es aclaración legítima: mostrar motivo, diagnóstico seguro y permitir corregir/reintentar por decisión humana.

### S4 · Resultado

```
Resultado de investigación       [Estado real]     [ Nueva consulta ]
Resumen de situación y siguiente acción (mapeo del estado técnico)
┌ Propuesta ─ Evidencia ─ Validación ─ Actividad ┐
│ Contenido de la pestaña                       │
│                                              │
└──────────────────────────────────────────────┘
[ Exportar informe ] [ Abrir resultados ]
```

| Pestaña | Contenido respaldado por motor | Ausencia / límites |
|---|---|---|
| Propuesta | `draft.selected`, `draft.alternatives`, campos disponibles: título/pregunta/objetivo/método/datos/métricas/plan/referencias/limitaciones según schema real | si `selected=null`, «No se generó una propuesta completa». Alternativas reales solo si existen. No ofrecer selección automática de otra alternativa si el motor no la soporta; puede editar nueva consulta |
| Evidencia | `evidence.documents` título, año, ID, URL, score, resumen si existe; `statistics.corpus/topic` y líneas/reglas reales si existen | distinguir coincidencia léxica de pertinencia; mostrar cobertura del corpus y faltantes. «Sin resumen disponible» no significa artículo inválido. No inventar URLs ni prometer acceso. Abrir http/https solo a petición |
| Validación | dictamen final e inicial si existe, hallazgos con código/campo/severidad/mensaje/acción según esquema real, controles y limitaciones | null/{} = no ejecutada/no informada, nunca PASS. Diferenciar control K, validación del software y aprobación académica. No ocultar hallazgos críticos |
| Actividad | `role_exchanges`, `camel_turns`, `metrics`, `attempts`, tiempos, límites; mostrar roles activos y eventos reales con orden | 0 sesiones = diálogo no iniciado; no mostrar todos los agentes activos. Tokens null = no informado. No confundir llamadas con sesiones ni usar gráfico de confianza |

Para tablas extensas, usar Treeview con scroll y detalle seleccionado o texto de lectura; Markdown original exportable y/o representación legible, sin instalar visor pesado. Si se usan gráficos en la UI, solo de estadísticas reales ya presentes (p.ej. distribución temática o coincidencias con denominador); no es requisito un dashboard adicional. El notebook de reproducción analítica pertenece a la entrega del curso, no a la UX ni al runtime del producto. No añadir pantalla, pestaña, botón de acceso, rol o flujo de profesor. El informe se guarda en `.md` con JSON y traza por corrida, no PDF nuevo. Botón abrir carpeta usando mecanismo seguro del SO. Si no hay reporte, deshabilitar exportar con explicación. Si hay reporte parcial, exportar etiquetado. No permitir enlaces `file://` arbitrarios desde la respuesta del modelo. Mostrar aviso de revisión humana en toda salida.

## 4. Mensajes por estado

| Estado | Lenguaje recomendado | Acción |
|---|---|---|
| SUCCESS | «Propuesta preliminar generada; controles del sistema superados» | consultar método y evidencia, exportar; revisión académica humana externa recomendada |
| PARTIAL con propuesta | «Propuesta disponible con aspectos pendientes» | mostrar riesgos y condiciones; editar o exportar |
| PARTIAL sin propuesta | «No se pudo completar la propuesta» | mostrar motivo, datos recuperados y diagnóstico; no inventar campos |
| NEEDS_CLARIFICATION | «Necesitamos precisar tu idea» | responder preguntas reales; nueva ejecución manual |
| FAILED | «No se pudo completar el análisis» | explicar causa conocida o incertidumbre, conservar entrada; reintentar solo si decide |

`PASS` del software no es aprobación de tesis. Si no hay evidencia suficiente, no promover sugerencia a conclusión. No cuantificar «probabilidad de éxito». No confundir similitud con confianza.

## 5. Casos de uso genéricos y pruebas

- U-C1 estudiante con idea amplia sin restricciones: permitir envío, obtener aclaraciones o resultado real; no exigir rellenar todo.
- U-C2 idea y restricciones completas: preservar presupuesto cero, plazo, datos, hardware; observar conversación si el TaskSpec es válido y no pide aclaración. No asumir SUCCESS.
- U-C3 respuesta a preguntas: contexto se conserva, nueva corrida explícita, trazas únicas y parent ID opcional.
- U-C4 tema fuera de corpus o datos sin permisos: permitir entrada natural; mostrar insuficiencia/limitaciones, no forzar éxito.
- U-C5 respuesta inválida o API timeout: UI sigue usable, devuelve estado y motivo, permite editar/reintentar sin doble envío.
- U-C6 dos investigaciones consecutivas: IDs y archivos distintos, misma credencial en memoria si usuario lo permite; respeto rate-limit entre ejecuciones.

Los casos offline se prueban con salida contractual etiquetada como fixture o transporte simulado; esos datos no deben quedar en la vista de producción ni en los resultados reales. Prueba viva G2 con DEV01 público u otra consulta razonablemente cubierta, usando restricciones estructuradas de su fixture real. No usar holdout ni seleccionar únicamente ejemplos para hacer una falsa demostración universal.

## 6. Resultados analíticos útiles para el estudiante (U13)

Aplicar 09 sin añadir una pantalla docente ni un dashboard científico completo. En la pestaña Evidencia del resultado actual, separar tres cosas: (a) documentos recuperados (hasta 5), (b) documentos efectivamente citados en la propuesta/informe cuando existan, resolviendo IDs autorizados y mostrando título/URL, y (c) datos de calidad/cobertura relevantes de `evidence.statistics`. Mostrar al menos el total de documentos del corpus, cuántos tuvieron coincidencia léxica positiva con esta consulta y cuántos carecen de resumen, con denominadores reales y explicación corta. Opcionalmente una barra temática sencilla si es útil, calculada desde `statistics.topic`; no exportar al producto las 18 visualizaciones del notebook. Distinguir coincidencias de antecedentes pertinentes y evidencia de acceso a datasets. No generar una recomendación o alerta crítica a partir de un score, número de coincidencias o porcentaje de faltantes sin control validado. Si hay citas no autorizadas, no mostrarlas como referencias comprobadas; mantener el hallazgo y dictamen del motor, no esconderlo. Si `selected=null`, indicar que no existe propuesta/citas de propuesta; los documentos recuperados siguen siendo visibles como antecedentes candidatos. Si hay líneas de investigación disponibles en el paquete, mostrar como contexto preliminar con procedencia; no inferir que son oficiales, pertinentes o que aprobarán la tesis. Mantener los indicadores ligados al mismo run ID; no recuperar otra consulta para rellenar la pestaña. El estudiante no necesita conocer TF-IDF para entender qué encontró el sistema, qué usó y qué falta verificar.

## 8. Operación desde el punto de vista del estudiante (v1.3)

El flujo de 10 no convierte al estudiante en administrador cloud. La acción principal genera propuesta solo si hay configuración viva válida; acción secundaria «Explorar antecedentes sin IA generativa» siempre disponible con corpus sano. Si no configuró proveedor, el clic en analizar abre diálogo de configuración, no envía nada. Un único panel inicial explica con palabras sencillas: clave propia, modelo, plan Free Tier sin facturación, cuota variable, envío a Google y uso de datos en servicio gratuito. Confirmar Free Tier y uso de datos no confidenciales, introducir la clave; la app gestiona los límites internamente sin pedir RPM, TPM ni margen. No recopilar fecha de nacimiento, correo, identidad ni datos de cuenta. El botón confirmar prepara sesión; no prueba conectividad por sí solo. Si ya configuró, no repetir preguntas, incluso tras reiniciar; si cambió la clave o un 429 incierto, solicitar revisar configuración. Si no puede verificarla, ofrecer explorar sin LLM. No exigir un formulario adicional para consultar antecedentes.

| Estado / condición | Mensaje y acción prioritaria |
|---|---|
| Sin clave / consentimiento / cuota verificada | «Puedes explorar antecedentes sin IA. Configura Gemini solo para generar propuesta». |
| Cupo local insuficiente | «Se alcanzó el límite local de uso de las últimas 24 horas. Tus resultados anteriores se conservan; puedes explorar antecedentes». No atribuirlo a agotamiento oficial del proveedor. |
| 429 no distinguible / RPD / billing | «El proveedor limitó el acceso. Revisa límites y plan en AI Studio; no se realizará otro intento automáticamente». |
| 401/403, 404 | «Revisa la clave o disponibilidad del modelo». No sugerir pagos o cambiar automáticamente proveedor. |
| Timeout/TLS | «No se completó la conexión. Conservamos la evidencia disponible. Revisa red/certificados o explora localmente». |
| Payload fuera de límite | «La consulta o contexto excede el límite local. Reduce información innecesaria». No borrar contenido en silencio. |
| Exploración local | «Solo recuperación documental · sin llamadas al LLM · no genera propuesta ni dictamen». Lista real y exportación de antecedentes, sin tabs de propuesta vacías engañosas. |

Indicador discreto en Actividad: intentos de esta consulta, uso local 24 h y tokens conocidos/faltantes; jamás «saldo Gemini». Un resultado anterior puede volver a visualizarse/exportarse sin repetir consulta ni gastar. No introducir chat ilimitado, caché cloud, múltiples cuentas, gestión de modelos, roles docentes ni un dashboard de facturación. O10 se acepta con pruebas reales de interfaz offline, no wireframe.

## 9. Revisión de usabilidad y seguridad v1.4

El flujo habitual sigue siendo abrir → escribir idea → analizar, con contexto opcional y configuración de sesión separada. No incorporar formularios de auditoría, pantallas de QA, notebook, profesor ni asesor. El alumno no debe saber RPM/TPM ni introducir límites: la app los gestiona y una configuración única de Free Tier de la sesión basta. Si no hay capacidad local, la acción primaria disponible es «Explorar antecedentes», con explicación de cómo activar generación. No exigir registro o licencia de uso en cada clic. No ocultar el modo actual: «local, sin generación de propuesta» vs «envía datos a Gemini». Un botón de revisión de idea no es reintento automático.

Si el texto contradice un campo declarado, validar lo que sea comprobable por lógica local y permitir editar; no prometer extracción universal ni inventar valores. El resultado muestra primero qué se obtuvo, qué falta y una acción útil; detalles de consumo/protocolo en Actividad. Evitar mostrar todas las métricas como dashboard obligatorio. Citas «identificador autorizado» no son certificación de fuente ni aprobación. No renderizar HTML/JavaScript, fórmulas ejecutables, imágenes remotas ni links del LLM automáticamente; mostrar texto plano y abrir solo enlaces http(s) conocidos de evidencia por clic explícito. Validar rutas exportación y no sobrescribir sin confirmación. No mostrar contenido rechazado como resultado validado. Si falla persistencia, conservar vista en memoria si es seguro, informar «no se guardó» y ofrecer exportar a ubicación elegida; no fabricar path.

Worker único y cola ya definidos: no implementar streaming, cancelación forzada o callbacks de progreso si no existen. Prueba U05/U12 con resultado lento, doble clic, cambio de modo, cierre de ventana y excepción; ningún callback actualiza widgets fuera del hilo principal. Simular tres tareas de uso genéricas: idea abierta, consulta concreta con restricciones y consulta sin API. Verificar que se preserva entrada, que los estados se distinguen y que la tarea se completa con pocas acciones; registrar checklist real, no afirmar estudio de usabilidad con usuarios si solo probó el equipo.

## 10. Rediseño UI/UX v1.7 (8-dic-2026)

**Toolkit.** Se mantiene Tkinter/ttk con tema `clam` y un sistema de diseño propio (`src/ui_theme.py`, `src/ui_charts.py`). Se evaluaron PySide6/Qt (100+ MB, empaquetado y esfuerzo desproporcionados), wxPython (dependencia nativa pesada) y una interfaz web/Electron (rompe el launcher offline y el ZIP reproducible). El sistema propio no añade dependencias, funciona sin red y conserva la distribución S/0.

**Identidad.** Paleta académica sobria (azul profundo, superficies blancas, grises de texto con contraste AA), tipografía Segoe UI con jerarquía H1/H2/cuerpo/caption, espaciado consistente, tarjetas con borde de 1 px, badges de estado, botones primario/secundario/ghost y estados disabled visibles. No hay menús administrativos, consolas ni formularios de depuración.

**Arquitectura de información.** Cabecera con marca, estado de sesión y configuración. Barra lateral: consulta, contexto opcional plegado y colección documental. Espacio de trabajo: acción principal «Analizar mi idea», secundaria «Explorar antecedentes documentales», y una franja de etapas con eventos reales. Resultado en pestañas: Resumen, Propuesta, Evidencia, Validación, Lectura, Informe y Actividad. «Nueva» reinicia el espacio sin reconfigurar la sesión.

**Resultados y analítica.** Resumen con métricas reales (intentos, sesiones, tokens informados, documentos) y cobertura léxica; nunca confianza inventada. Evidencia con tabla y gráfico de barras calculado desde el `EvidencePack` del run visible; se rotula como similitud TF-IDF, no probabilidad ni calidad. Propuesta con campos tipográficos; validación con hallazgos y severidad; actividad con eventos del pipeline y detalle técnico secundario. el corpus se explica (119 documentos, snapshot 2026-11-30, sin búsqueda en vivo).

**Accesibilidad y prevención de errores.** Contraste AA en texto principal, foco visible, botones deshabilitados coherentes, textos con `wraplength`, ventana redimensionable (mín. 1000×680) y scroll en consulta/resultados. DPAPI se verifica con una prueba real de ida y vuelta (no omitida) y con reapertura persistida. Los estados de error conservan resultados previos, explican la causa y no simulan éxito.

**Evidencia visual real.** `scripts/ui_review.py` ejecuta la app y captura `results/qa/ui/`: inicio, configuración, procesamiento, antecedentes local, gráfico léxico, resultado completo (fixture declarado), propuesta, validación, actividad real (pipeline offline sin cliente), parcial/aclaración, error/recuperación, segunda investigación y reapertura con DPAPI. Las capturas provienen de la ventana ejecutada (PrintWindow), no de mockups.

**Pruebas.** La suite modular queda en 276 casos (1 skip de DPAPI no aplicable), el monolito en 226 y el paquete en 110. Se añadieron pruebas de gráfico/cobertura reales, reset de métricas en error, nueva investigación, estilo primario y roundtrip DPAPI real. G2 sigue pendiente y G4 no se declara aceptado; corpus, holdout, V03 y notebook no se modificaron.

## 11. Cierre de defectos G2 v1.8 (8-dic-2026)

El run real `b8a2418b803e42a4a619f9881d0d5d4e` (PARTIAL/REVISE) se conserva como evidencia y como fixture de presentación etiquetado; no se repite ni se presenta como SUCCESS.

- **Restricciones:** la normalización determinista combina formulario y texto explícito en `months`, `budget` (incluido S/0), `data_access`, `data_constraints` y `hardware`. Registra `constraint_sources` (formulario, texto, inferido, desconocido) y `constraint_conflicts`; `plan_within_months` se calcula cuando hay plazo. No inventa valores.
- **Evidencia:** el EvidencePack informa documentos con/sin resumen y la UI advierte cuando ningún documento tiene contenido inspeccionable. La similitud TF-IDF no se presenta como pertinencia ni verificación científica; las referencias muestran metadatos y la columna «Resumen».
- **Grounding correctivo:** cada hallazgo se transfiere a S2 con código, severidad, mensaje y acción (`corrective_brief`), y la traza explica los 0 hints sin forzar PASS.
- **Resumen:** propuesta, viabilidad, riesgos y acciones; la telemetría de API se movió a Actividad. Se eliminó la duplicación de estado.
- **Propuesta:** secciones visuales para pregunta, objetivo, metodología y datos; alternativas con razón, supuestos y limitaciones; cronograma como tabla; referencias resueltas; scores con 3 decimales y JSON intacto.
- **Informe/validación:** Markdown renderizado sin sintaxis innecesaria; validación en español con severidad, problema y acción, separando validación determinista de auditoría semántica. Los resultados PARTIAL/REVISE explican cómo continuar y habilitan «Reintentar» solo con nuevas precisiones.
- **Evidencia visual:** 20 capturas en `results/qa/ui/` (incluye seis del run real como fixture declarado). Regresión: 291 modulares, 241 monolito, 110 paquete (1 skip de fixture no empaquetado).

## 12. Cierre definitivo de aceptación v1.8 (run a2b015b9)

- **IDs tipados:** los `document_id` (D…) y los `line_id` (L…) son espacios de nombres distintos. Un ID de línea nunca cuenta como referencia bibliográfica: se mueve a `research_line_ids`, se muestra como contexto y no dispara `REF_UNKNOWN`; una propuesta sin `document_id` válidos sigue bloqueada. El control K verifica ambos espacios con alcance explícito y no valida contenido ni pertinencia.
- **Hallazgos semánticos pendientes:** si S2 no concluye o no existe auditoría semántica final, los hallazgos semánticos iniciales se conservan como `pending`/`resolution=pending` y se agrega `SEMANTIC_REVIEW_PENDING`. No se interpreta su ausencia como resolución; el estado permanece REVISE/PARTIAL.
- **Evidencia visual:** capturas del run v1.8 en `results/qa/ui/` (resumen, propuesta, evidencia, validación con pendientes e informe), además de las del run v1.7.
- **Regresión:** 300 modulares, 250 monolito, 110 paquete (1 skip fixture).
