# 00 · Mandato técnico y límites de cierre

> **Ejecución v1.6 (Flash + MCP):** La v1.6 cambia el protocolo de ejecución, no el alcance funcional ni la identidad experimental. Aplicar 12 como autoridad exclusiva de organización del trabajo; 05 conserva los 69 requisitos. DeepSeek V4.1 Flash 1017 / high es el agente de construcción; Gemini es el LLM del producto. No mezclar credenciales, cuotas ni configuraciones. Los MCP de desarrollo son opcionales, sujetos a 13; no son actores ni dependencias del producto.

**Versión:** 1.6 (contratos funcionales v1.4 conservados). **Responsable de decisión:** Alex/coordinador. **Ejecutor:** agente de ingeniería local. **Presupuesto:** S/0. **Ámbito:** software y notebook analítico. **No incluye:** paper, LaTeX, PDF académico ni presentación.

## 1. Resultado de producto

ThesisAgent AI ayuda a un estudiante de Ingeniería de Sistemas a pasar de un interés abierto a una propuesta preliminar de tesis con pregunta, objetivo, metodología, requerimientos de datos, métricas, planificación, evidencia documental y dictamen. Puede pedir aclaraciones, devolver resultados parciales o rechazar una propuesta. No formula una tesis completa, no verifica originalidad, no concede permisos de datos ni constituye aprobación académica. Se mantiene el aviso de asistencia preliminar y revisión humana externa exigido por los controles originales; no implica que exista un asesor como actor, usuario o módulo de la aplicación. El alcance documental está acotado a IA, analítica de datos e ingeniería de software, no a todo conocimiento científico.

Dos entregables distintos, una base analítica trazable:

- **Producto, único usuario objetivo: estudiante.** aplicación local Windows por doble clic, lenguaje natural, contexto opcional, preguntas dinámicas, resultados y evidencia reales; generación con Gemini y exploración documental sin LLM como continuidad explícita; no requiere comandos para cada uso.
- **Evidencia académica para el curso de Analítica de Datos:** `ThesisAgent_Analitica_CRISP_MLQ.ipynb`, ejecutable en Google Colab, que reproduce la analítica, el ranking y la evaluación disponible y muestra su conexión con el pipeline; sin clave ni LLM en el recorrido obligatorio. El notebook también debe ser reproducible localmente. La demostración GUI no se ejecuta dentro del runtime remoto de Colab.

El profesor que califica la PC4 debe poder verificar la parte analítica de modo independiente. Es un evaluador externo del proyecto de ingeniería, no un profesor revisor de tesis, asesor, operador ni usuario del producto. No diseñar un panel de docente, roles, permisos, flujos de revisión o aprobaciones para él. El notebook se entrega al coordinador para abrirlo en Colab y demostrar el trabajo del equipo; no es una pantalla de la aplicación. Un notebook con figuras copiadas, tablas escritas a mano o llamadas a un LLM en lugar de modelado no cumple. El notebook debe construir una narrativa analítica continua: pregunta → método → resultado cuantificado → interpretación → limitación → decisión que alimenta el paso siguiente. Aplicar 04 y N13–N16 de 05.

## 2. Jerarquía de autoridad

1. Enunciado `PC4.pdf`, págs. 2–6 y 8: tema, seis roles descritos (mínimo cinco), Python, pandas, NumPy, visualizaciones, AutoGen/CAMEL; `main.py` único, README de modelado/evaluación y requirements; fases CRISP-ML(Q) si aplican.
2. Contratos ratificados `results/decisions/A03.md`, `docs/PLAN_OPERATIVO.md`, `docs/CONTROL_CALIDAD.md`, `config/project.json`. Preservar firmas, semántica y límites del experimento.
3. Evidencia material del código y los datos versionados, PR #31 y resultados locales; un mensaje de agente no sustituye un archivo o una prueba.
4. Esta extensión v1.6, que especifica las mejoras posteriores a V03. El notebook en Colab es obligatorio por la solicitud comunicada del profesor del curso y ratificada por el coordinador; la UX de doble clic es una decisión del coordinador. No son citas textuales del PDF. La exigencia de entrega monolítica permanece; el notebook es evidencia académica de la PC4, no dependencia del ejecutable.
5. Documentación técnica primaria en `07_FUENTES_VERIFICADAS.md`. Si hay discrepancia entre docs actuales de un framework y la versión instalada, manda la versión ratificada y la prueba local.

Si hay conflicto, registrar la evidencia y resolución en 08; no alterar requisitos históricos en silencio. No se conoce una nueva fecha oficial de entrega; la original del 1-dic-2026 ya pasó. No inventar plazos ni declarar envío al profesor.

## 3. Baseline verificado por consulta remota el 7-dic-2026

| Hecho | Identidad / evidencia |
|---|---|
| main histórico | `30a0c915c80aba1d8f6b3fb1b07655c5a4215e7b` |
| árbol | `32770c29ad9795577362f176df48900f9b23adf3` |
| corpus | `ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba`, 119 registros |
| V03 | PR #31 head `c20c44385be26ca07691950d0cbcbc5b1ae7c2c9`, abierto y bloqueado al consultar; no asumir fusionado |
| freeze hash reportado | `6992be368a020b0cf98bfdc3a3b077c165e78d26e2243dc1e03e99c9693db85b` |
| entorno común | CPython 3.12.16 reportado; `requirements-common.lock.txt` |
| modelo | `gemini-3.1-flash-lite`, Gemini Developer API, endpoint OpenAI compatible |
| pruebas históricas | 132/132 offline, reportadas por los agentes; NO son pruebas de una nueva release |

No acceder al holdout, ni buscarlo, abrirlo o copiarlo. Los resultados V03 públicos son suficientes. No repetir V03. Las claves, checkpoints privados, asignaciones ciegas y consultas reservadas no entran en Git, notebook, ZIP ni registros compartidos. No pedir API key por chat. No habilitar facturación.

### Situación local informada, aún por comprobar

- Distribución `delivery/technical-package/ThesisAgentAI/` (en el equipo del coordinador se reportó bajo `PC4`, fuera de la raíz modular; localizar la ruta real, no asumirla). `main.py` monolítico de 7 158 líneas, 104/104 pruebas offline reportadas, 46 archivos, lanzador PowerShell. El contenido actual no fue inspeccionado directamente por quien redacta estas especificaciones.
- Dos demos reales fallaron en llegar a la conversación: 194638 `NEEDS_CLARIFICATION` (2 llamadas, 470 tokens, 0 sesiones, timeout y HTTP 200); 195055 `PARTIAL / task_spec_missing` (1 llamada, 533 tokens, 0 sesiones). Las duraciones consola vs JSON pueden tener alcances distintos: primera 76 s externa frente a 38.109 s pipeline. No mezclar.
- El primer JSON muestra `months`, `budget`, `data_access` nulos, recuperación de cinco títulos poco pertinentes y posibles caracteres mal decodificados en PowerShell. No inferir corrupción del corpus: verificar bytes/lectura UTF-8.
- `src/m01.py:336–382` sí demuestra que `constraints` se construye copiando valores del request; el `main.py` modular envía `months=None`, `career=None`, `skills=[]`, `data_constraints=[]`, sin budget/hardware/data_access. Revisar el monolito antes de afirmar que tiene el mismo defecto.
- No se conoce la causa exacta del segundo `task_spec_missing` sin el archivo local y su diagnóstico. El parser del baseline exige JSON directo y tipos; esto es un punto de inspección, no una conclusión.

## 4. Decisiones de arquitectura

- Fuente de desarrollo modular y exportación monolítica reproducible; el ejecutable distribuible no importa `src/`. No editar dos implementaciones a mano. Conservar el generador existente o documentar la ruta unívoca para regenerar. No cambiar el árbol congelado; usar rama de cierre posterior con origen trazable y worktree limpio cuando convenga.
- GUI preferida: Tkinter/ttk local, verificada con `python -m tkinter`; no añadir servidor, autenticación, DB, React, Docker, GPU o servicios pagos. Si Tcl/Tk no está disponible, intentar resolver entorno Python compatible sin reinstalar innecesariamente. Fallback funcional permitido y documentado: un lanzador interactivo local por doble clic que conserve todos los contratos y resultados; una alternativa GUI requiere justificación concreta, no cambio por moda. La interfaz gráfica es el objetivo; fallback no equivale a gate UX completo.
- Analítica: DataEngine TF-IDF y coseno sobre corpus versionado, mismo código/parámetros, pandas/NumPy y gráficos para inspección. No introducir clasificación, predicción, embeddings, búsqueda web en vivo, entrenamiento LLM o algoritmos ajenos solo para aparentar analítica.
- Notebook obligatorio como artefacto de reproducción y sustentación académica de la PC4; no como función para un segundo usuario del producto. Extrae/importa el mismo DataEngine sin iniciar GUI ni LLM; demostrar equivalencia con distribución. No mantener un tercer ranking manual.
- Reutilizar AutoGen 0.2.40 y CAMEL 0.2.80, OpenAI SDK, Python 3.12 y lock. No migrar frameworks. `18` llamadas máximas, `180` s presupuesto del motor, `2` sesiones, `3` pares iniciales y `1` correctivo, 12 RPM/5 s como política operativa. Verificar el control compartido entre ejecuciones GUI; no aumentar límites sin aprobación. No prometer cuota actual: el 44/500 histórico no es saldo presente.

## 5. Fuera de alcance / decisiones reservadas

No reescribir paper/presentación, cambiar el corpus congelado, optimizar el ranking contra holdout, agregar resultados humanos ficticios, construir un sistema web distribuido o publicar secretos. No cambiar la rúbrica ni los criterios de SUCCESS para hacer demos exitosas. No realizar evaluación humana en nombre de Farid/César. No fusionar PR bloqueado ni eludir protección. No abrir o mover archivos reservados. Si se requiere nueva llamada en vivo, Alex autoriza e introduce la clave en la interfaz; el agente no la recibe. Si el notebook no puede probarse realmente en Colab, deja `PENDIENTE_COLAB` y pasos concretos para que Alex ejecute; no declarar compatibilidad validada hasta que se pruebe. El entregable `.ipynb` sigue siendo obligatorio.

## 6. Decisión transversal v1.2: analítica operativa, no paralela

`09_INTEGRACION_ANALITICA.md` es la especificación normativa de integración, complementaria de 02 y 04; ante ambigüedad sobre la conexión entre analítica, agentes, interfaz y evidencia académica, aplicar 09 y registrar cualquier conflicto con A03. No modifica A03 ni el snapshot. El notebook reconstruye y comprueba la analítica utilizada por el producto y su transferencia efectiva al pipeline, no solo una presentación visual. La aplicación no depende de Colab, no ejecuta un notebook por cada consulta y no envía la totalidad de las gráficas al LLM. El estudiante recibe resultados accionables respaldados por las salidas reales; el profesor del curso evalúa los artefactos, no es un actor del producto.

La revisión directa del commit congelado identificó dos brechas verificables: `_get_engine` crea un motor cuando no se inyecta, pero `run_dialogue` consulta `config.get('data_engine')` y el camino por defecto no lo propaga explícitamente; `_M02Roles.dispatch_evidence` omite `research_lines` aunque el CSV autorizado y `build_evidence` existan. Son hallazgos del snapshot, no diagnósticos confirmados del monolito local. CF-01/02 comprueban su vigencia, CF-03 integra la solución mínima si procede y CF-05 demuestra la conexión con las mismas funciones. La corrección será posterior a V03 y no permite atribuirle resultados históricos. No crear agentes adicionales, búsqueda en línea, un nuevo ranking ni duplicar implementaciones. No aumentar llamadas para demostrar el uso de una herramienta opcional.

## 7. Decisión transversal v1.3: operación con presupuesto S/0

Aplicar 10_OPERACION_RIESGOS.md como autoridad normativa complementaria de release sobre admisión de red, privacidad, cuotas, límites, retry y continuidad. Mantener el modelo `gemini-3.1-flash-lite` y endpoint ratificado si están disponibles en proyecto gratuito; nunca fallback automático, facturación, herramientas remotas adicionales ni rotación de claves para eludir cuotas. El presupuesto académico S/0 no se certifica por tener una clave: el usuario debe verificar el plan y uso en AI Studio. Las nuevas guardas locales no son cuotas de Google (18 intentos/run, 36 intentos/24 h, margen y control de volumen según 10). No atribuirlas a A03/V03. `gemini-3.5-flash-lite` es candidato futuro según calendario del proveedor (retirada anunciada 7-may-2027 del modelo actual), no una obligación nueva. En caso de falta de red, consentimiento o cuota, la app sigue accesible para recuperar antecedentes reales localmente; no genera propuesta ni aprobación. G2 requiere diálogo real. La entrega académica y Colab no consumen Gemini. Alcance de uso: prototipo local controlado para estudiantes adultos en Perú, sin despliegue público; no introducir roles adicionales. O01–O14 y matriz OP01–22 deben constar en aceptación, sin nuevos proyectos, servidores ni tareas paralelas.

## 8. Revisión crítica v1.4: decisiones de cierre, no ampliación de alcance

Leer primero `11_REVISION_SENIOR.md` (resumen de decisiones y hallazgos), después los documentos por tarjeta. 05 es la única matriz de aceptación de esta extensión; las cláusulas detalladas de 02/03/04/09/10 explican cómo cumplirla, no constituyen proyectos adicionales. A03 y V03 conservan su identidad histórica. Para release, las cláusulas v1.4 integradas en cada documento precisan las anteriores; no se cambia el límite de gasto ni se elimina evidencia. Si aparece conflicto con el enunciado, se registra y resuelve sin aparentar cumplimiento. No exigir certificación NIST, OWASP ni cumplimiento universal.

**Arquitectura de referencia congelada para el cierre:** composición de funciones puras y orquestación acotada; no introducir microservicios, framework nuevo, base vectorial, segundo LLM, supervisor LLM, frontend web o RAG remoto. La GUI y CLI son adaptadores del mismo servicio; el notebook es evidencia del curso. Seis roles funcionales y proxy auxiliar, sin afirmar que los seis sean instancias AutoGen ni seis LLM. La exigencia docente específica Grounding Agent (AutoGen) se comprueba con R15/R18 y la decisión de 09 §10. La evaluación semántica es una segunda revisión del mismo modelo y no una validación humana independiente. Los controles deterministas no prueban verdad científica.

El costo de implementar también importa: reutilizar tests/funciones existentes; una evidencia puede satisfacer varios criterios; no generar documentos extra de trámite. Evitar más iteraciones especulativas de specs mientras no exista evidencia nueva. El objetivo es una release académica aceptada, no un SaaS listo para producción. El coordinador autoriza una demo viva y ejecuta Colab si el agente carece de acceso. Si no hay aceptación real, entregar candidato con pendientes, nunca inventar resultados.
