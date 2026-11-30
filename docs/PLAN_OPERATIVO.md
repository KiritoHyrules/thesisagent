# PC4 · Grupo 4 — Plan de ingeniería y Kanban operativo

**Proyecto:** Sistema Multiagente para Gestión Inteligente de Tesis (nombre provisional: ThesisAgent AI)  
**Curso:** Analítica de Datos · FIIS-UNI · 2026-II  
**Equipo:** exactamente 3 integrantes (I1, I2, I3)  
**Entrega:** martes 1 de diciembre de 2026; hora por confirmar con el docente.  
**Estado:** versión 3.0, candidata a revisión del coordinador, fundación del repositorio y diseño de referencia para iniciar; dependencias, modelo y disponibilidad efectiva de fuentes sujetos a PoC. Ningún componente se considera implementado por aparecer en este documento.

> Este documento es la guía única de coordinación. No es el paper de resultados ni una evidencia de ejecución. Decisión ratificada: Python local + VS Code + GitHub para desarrollar, probar, experimentar y exponer. No se prepara notebook ni entorno Colab. El repositorio es el único origen del código. El enunciado pide main.py; la modularidad interna de src/ facilita el trabajo paralelo, con main.py como entrada. Si el docente exige literalmente un único archivo, el coordinador confirma y resuelve ese formato antes de entregar; no se mantiene una segunda implementación.

## 1. Objetivo, alcance y criterio de éxito

Construir y evaluar un asistente que transforme la necesidad de investigación de un estudiante de Ingeniería de Sistemas en alternativas de tema, una propuesta metodológica y un plan preliminar, con evidencia científica trazable. El alcance inicial se limita a IA, analítica de datos e ingeniería de software; son categorías operativas, no líneas oficiales de la UNI.

**Entrada:** consulta en lenguaje natural; carrera, interés, habilidades, plazo, restricciones de datos/recursos cuando estén disponibles.  
**Salida:** estado de ejecución; hasta tres alternativas fundamentadas (menos cuando no haya evidencia); una propuesta desarrollada (título, pregunta, objetivo, antecedentes, método, datos, métricas pertinentes, cronograma, riesgos y referencias); y registro de la colaboración. El estudiante podrá elegir otra alternativa en una consulta posterior. No se garantiza originalidad, aprobación institucional ni disponibilidad de un dataset externo.

**Fuera de alcance:** autenticación, asignación de asesores, gestión administrativa, entrenamiento de un LLM, infraestructura distribuida, chatbot web independiente, búsqueda web en vivo obligatoria, base vectorial, scraping masivo, detección de plagio. No implementar clustering, embeddings ni predicción solo para añadir algoritmos.

### 1.1. Trazabilidad con el enunciado

| Exigencia PC4 | Solución | Evidencia de aceptación |
|---|---|---|
| Tema grupo 4: tema, metodología, planificación; repositorios de tesis, líneas, artículos | Corpus de tesis y artículos + inventario de líneas y reglas con fuentes | Archivos trazables, propuesta y limitaciones |
| Mínimo 5 agentes; seis roles descritos | Seis agentes funcionales + proxy auxiliar | Instancias y trazas de cada rol |
| ConversableAgent, AssistantAgent, UserProxyAgent | AutoGen 0.2 como candidato de compatibilidad | Imports, conversaciones, herramienta real ejecutada |
| Conversation Programming y flujo estático/dinámico | Orquestación bilateral, condiciones programadas y correcciones | Registro de mensajes, transiciones y causas de cierre |
| Grounding Agent | Conocimiento preventivo y correctivo | Reglas con fuente, diagnóstico y cambio observable |
| CAMEL: Task Specifier, Role Playing, Inception Prompting | Protocolo bilateral Coordinator/Data Analyst; paquete oficial si PoC lo permite | Prompts, turnos Instruction/Solution y cierre local |
| Role Flipping, bucles, terminación | Validación de formato y límites duros; detección parcial semántica | Pruebas de mensajes inválidos y agotamiento |
| Python, pandas, numpy, matplotlib/seaborn, LLM y analítica | EDA y recuperación textual con TF-IDF/coseno | Resultados reproducibles y figuras |
| CRISP-ML(Q) si amerita | Seis fases adaptadas | Correspondencia de fases con evidencia |
| Paper LACCEI 2025 9–10 páginas, IEEE, IMRyD | Paper final con datos reales | Revisión de formato y referencias |
| Presentación de 8 apartados | Diapositivas y demo | Ensayo completo |
| Código, README, requirements | Repo local, punto de entrada main.py, README y requirements | Clonado limpio y ejecución |

## 2. Cierre científico y decisiones

- AutoGen (Wu et al., 2023, v2, secciones 2.1–2.2 y aplicaciones A3/A4) aporta abstracciones conversacionales, herramientas y control. CAMEL (Li et al., 2023, v2, secciones 3.1–3.2 y 4) aporta un protocolo cooperativo de roles asimétricos. No son dos sistemas de negocio separados.
- No es necesario utilizar una API específica de nested chats. Se aísla lógicamente la díada: terceros no hablan directamente dentro de su diálogo. Los resultados de herramientas y las observaciones se incorporan como datos estructurados.
- El grounding inicial y correctivo se inspira en ALFWorld; las reglas de tesis son una adaptación que requiere prueba propia. La última revisión de NotebookLM confirma que el texto no identifica las tareas cuyos fallos guiaron las reglas ni demuestra independencia respecto de las 134 tareas evaluadas. Esto no demuestra fuga de información; significa que no se puede descartarla con el manuscrito. No atribuir una partición dev/test a los autores. En nuestro estudio se separan explícitamente los casos.
- El cierre local de CAMEL no equivale a validación global. Reiniciar una sesión de corrección con contexto resumido es una decisión de ingeniería, no una eficacia demostrada por los papers.
- Los controles sintácticos no detectan todas las inversiones semánticas. Reportar alcance y limitaciones.
- OptiGuide muestra diferencias entre configuraciones, no causalidad exclusiva del número de agentes. No extrapolar porcentajes de MATH, ALFWorld, CAMEL u OptiGuide a tesis.
- Se utilizará un mismo LLM para todos los roles, salvo que la PoC obligue a modificarlo; en evaluación el modelo será el mismo en ambas configuraciones.

**Elección principal:** Python local (3.12 candidato) + GitHub + VS Code; ejecución, pruebas, demo y evaluación desde el mismo repositorio. Sin notebook. El LLM puede usar una API remota; local describe el entorno de Python, no necesariamente el alojamiento del modelo.

**Política de presupuesto:** no activar facturación ni adquirir servicios sin acuerdo explícito del grupo. Evaluar una API de nivel gratuito (candidato Gemini Flash disponible para la cuenta) o un endpoint compatible accesible; una suscripción ChatGPT no equivale a créditos API. No prometer cuotas. Evitar claves compartidas por mensajes o commits. Modelo local solo si ya existe hardware y funciona razonablemente; no dedicar horas a instalar un modelo grande.

## 3. Metodología y gestión

| CRISP-ML(Q) | Actividades | Control de calidad |
|---|---|---|
| Comprensión de negocio y datos | A01–A03, D01 | Objetivo, fuentes, restricciones, contratos y riesgos |
| Ingeniería de datos | D02–D03 | Esquema, duplicados, trazabilidad, faltantes |
| Ingeniería del modelo | D04, M01–M03, V01 | Herramientas reales, protocolos, validaciones |
| Evaluación | V02, V03, E02 | Casos congelados, comparación pareada, logs |
| Despliegue | E01, E04 | CLI, ejecución desde clon limpio |
| Monitoreo/mantenimiento | M03, V03, E04 | Logs, errores, reintentos y guía de recuperación |

Kanban con columnas **Backlog → Ready → In progress → Review → Done**. Marcar bloqueo en la tarjeta sin moverla a Done. WIP global máximo 3 tarjetas en ejecución, una principal por persona. Una revisión corta no implica asumir una cuarta tarea principal. Una tarjeta está Ready si sus dependencias están satisfechas; Done requiere artefacto, prueba y revisión por otra persona. Cada integrante actualiza el estado, commit y resultado real. No esperar al cierre del paper para hacer pruebas.

**Ritmo:** sincronización de 10 min al iniciar bloque y antes de integrar; reportar bloqueos inmediatamente. Si GitHub Projects no está disponible, usar una sola etiqueta de estado por issue: `backlog`, `ready`, `in-progress`, `review` o `done`. `blocked` es adicional. Al migrar a Projects, trasladar los estados al campo Status y retirar las etiquetas de estado de las tarjetas; no mantener ambas representaciones.

## 4. Arquitectura y responsabilidades

```mermaid
flowchart TD
    U[Estudiante] --> P[UserProxyAgent]
    P --> T[1 Task Specifier]
    T --> G[5 Grounding preventivo]
    G --> C[2 Coordinator / AI User]
    subgraph CAMEL[Sesion bilateral CAMEL]
        C -->|Instruction + Input| A[3 Data Analyst / AI Assistant]
        A -->|Solution + Next request| C
    end
    A -. solicitudes permitidas .-> F[Funciones Python / proxy]
    F -. evidencia estructurada .-> C
    C -->|Cierre local o limite| V[4 Validation]
    V -->|rechazo| H[5 Grounding correctivo]
    H -->|nueva sesion acotada| C
    V -->|aprobacion| R[6 Report Generator]
    V -->|limite / evidencia insuficiente| Q[Salida parcial o fallo]
    R --> K[Control final Python]
    K --> O[Informe + estado + evidencias]
    K -->|inconsistencia no resuelta| Q
```

Grounding preventivo/correctivo es la misma instancia o el mismo rol reconfigurado, no dos roles adicionales. El código controla el flujo global. Coordinator asigna instrucciones, supervisa resultados y solicita cierre local. El proxy entrega consultas y ejecuta funciones autorizadas; `code_execution_config=False` para impedir ejecución arbitraria de texto generado. Se puede registrar `register_function` u otro mecanismo documentado de AutoGen; si el proveedor no soporta llamadas nativas, el proxy recibe solicitudes estructuradas, valida el nombre y parámetros y ejecuta el dispatcher local. No simular conversaciones ni herramientas en la demo final.

| Agente | Entrada y responsabilidad | Salida |
|---|---|---|
| Task Specifier | Perfil/consulta, sin inventar requisitos | `TaskSpec` y preguntas pendientes |
| Grounding | TaskSpec o hallazgos; consulta reglas y líneas verificadas | `GroundingHints`: IDs, restricciones, explicación y acciones |
| Coordinator | Tarea, reglas, evidencia, solución previa | `Instruction` y solicitud de cierre local |
| Data Analyst | Instrucciones y evidencia computada | Solicitudes de herramientas y `DraftProposal`; alternativas y método |
| Validation | DraftProposal, corpus, reglas y métricas | `ValidationResult`, hallazgos accionables |
| Report Generator | Propuesta y evidencia aprobadas | Informe estructurado; no agregar hechos nuevos |
| UserProxyAgent | Solicitud humana y solicitudes permitidas de herramientas | Mensaje de entrada y resultados verificables de ejecución |

### 4.1. Control de conversación

- Inception prompts separados para especificador, AI User y AI Assistant; incluyen tarea, roles, prohibiciones, reglas de comunicación y condiciones de finalización.
- Coordinator: emite una instrucción por turno, `Instruction: ...` y `Input: ...`, o exactamente `<CAMEL_TASK_DONE>`. No ofrece la solución.
- Data Analyst: emite `Solution: ...` y `Next request.`; si requiere herramientas, usa una solicitud estructurada incluida en la solución (o llamada nativa dentro de la fase de herramienta). No emite instrucciones al coordinador.
- Se conservan mensajes bilaterales reales en AutoGen. El orquestador transforma evidencia externa en un campo Input de la siguiente instrucción; no requiere una llamada adicional al LLM para reformular logs.
- Una sesión permite hasta 3 pares de instrucción/solución y un cierre local. Un mensaje malformado permite un único reintento dentro del presupuesto; si reincide, salida parcial/fallo con diagnóstico. Se detectan encabezados indebidos, falta de marcador y repetición exacta de mensajes normalizados; no afirmar que se detecta todo role flipping.
- Una sesión de corrección adicional como máximo después de la sesión inicial (2 sesiones totales por consulta). Grounding correctivo entrega IDs de reglas y hallazgos; se crea una sesión nueva sin historiales cruzados, conservando TaskSpec, evidencia y draft anterior. Si la cuota permite ampliar a dos correcciones, modificar configuración y documentar antes de evaluación.
- Presupuesto inicial: máximo 18 llamadas LLM y 180 s por consulta multiagente (configurables; el timeout efectivo por solicitud y el manejo de reintentos deberán probarse en PoC). No iniciar una nueva llamada cuando se agote el presupuesto. Si una API no permite cancelación inmediata, informar esta limitación. Herramientas predefinidas, no ejecución libre de código. Sin datos privados ni texto recuperado interpretado como instrucciones.
- Las llamadas fallidas, rate limits y mensajes rechazados se registran. No usar `except: pass`. La ejecución no continúa con datos inventados.
- Estados finales: `SUCCESS`, `PARTIAL`, `FAILED`, `NEEDS_CLARIFICATION`. El éxito requiere auditoría aprobada, integridad final y propuesta completa. Evidencia insuficiente es PARTIAL, no SUCCESS. `CAMEL_TASK_DONE` es solo cierre local. Si se alcanza límite sin una propuesta completa, conservar evidencia útil y explicar por qué.

## 5. Contratos técnicos v1 (acordar antes de trabajo paralelo)

**Convenciones:** UTF-8, Python 3.12 como candidato, diccionarios JSON serializables, snake_case, IDs estables, fechas ISO 8601, `null` para desconocido (CSV vacío), no NaN en JSON; evitar dependencias circulares. Interfaces públicas pueden usar dataclasses si se exportan al mismo JSON. Versionar los contratos exclusivamente en esta guía; comunicar cambios antes de integrar.

### 5.1. Datos

`data/documents.csv` (una fila por registro): `document_id,title,authors,year,document_type,institution,language,abstract,keywords,topic,doi,url,source,retrieved_at`

- `document_id`: identificador estable (ej. D0001, conservado en snapshot); `document_type`: thesis/article/preprint/other, según fuente.
- `title,url,source,document_type` obligatorios. Abstract ausente se marca; usar solo título en EDA/recuperación como fallback identificado. `topic` es categoría asignada por consulta o regla, no línea institucional; registrar criterio. No inventar autores, fechas, DOI ni metodologías.
- `authors`/`keywords`: texto separado por `;`; no construir DOI desde títulos.
- Dedupe: DOI normalizado, URL canónica o combinación título normalizado/año (revisar colisiones); conservar procedencia primaria y registrar removidos. Si diferentes fuentes reflejan el mismo artículo, solo un ID.
- `data/research_lines.csv`: `line_id,name,institution,scope,status,source_url,retrieved_at`. `status`: preliminary/official/unknown según documento, no inferir vigencia.
- `data/grounding_rules.json`: lista de `{rule_id,condition,guidance,source_url,source_note,kind}`; kind `institutional` o `methodological`. Una regla de ingeniería propia lleva `kind: design_policy` y una justificación, no cita institucional inventada.
- `data/source_manifest.json`: fuentes, consulta, período, fecha, conteos brutos/limpios, procedimiento, errores y permisos de reutilización conocidos. Guardar únicamente lo permitido; no copiar tesis completas. Si los abstracts no pueden redistribuirse, entregar script de obtención y snapshot permitido.
- Meta operativa 100–200 registros; no es requisito estadístico. Si la fuente es lenta, mínimo interno de trabajo 30–50 documentos útiles, incluyendo tesis y artículos, con líneas verificables. Si no se consigue, etiquetar como corpus parcial y reducir el alcance explícitamente. No fabricar volumen.

### 5.2. Interfaces

Firmas de referencia (no código ejecutado):

```python
# data_engine.py (I2)
class DataEngine:
    def __init__(self, path: str): ...
    def corpus_stats(self) -> dict: ...
    def retrieve(self, query: str, k: int = 5) -> list[dict]: ...
    def topic_stats(self, query: str) -> dict: ...
    def get_document(self, document_id: str) -> dict | None: ...
# validation.py (I3)
def validate_proposal(draft: dict, task: dict, evidence: dict, rules: list[dict]) -> dict: ...
def grounding_hints(task: dict, findings: list[dict], rules: list[dict]) -> list[dict]: ...
# pipeline.py (I1)
def run_pipeline(request: dict, *, config: dict | None = None) -> dict: ...
# evaluation.py (I3)
def run_baseline(request: dict, *, config: dict | None = None) -> dict: ...
```

I2 expone `DataEngine`, construido una vez por ejecución/lote con la ruta del corpus. I1 e I3 importan esa clase; no depender de variables globales ni del estado interactivo. A03 ratifica esta interfaz. `config` admite `corpus_path`, `lines_path`, `rules_path`, `results_dir`, `model`, `max_calls`, `max_seconds`, `max_sessions`, `max_pairs` y opciones de proveedor sin secretos. Rutas relativas al repositorio o absolutas; valores efectivos se registran sin credenciales. `retrieve` devuelve `[{document_id,title,year,abstract,url,score}]` (score coseno en [0,1], no probabilidad). Cero términos compartidos → lista vacía; no retornar resultados arbitrarios de score cero. Si corpus vacío/vocabulario vacío, error identificado. `topic_stats` documenta denominador y filtros. Se usan las mismas funciones en baseline y multiagente.

### 5.3. Ejemplos de payloads (sintéticos, no evidencias)

```json
{
  "request_id": "Q001",
  "query": "Quiero investigar IA aplicada al tráfico",
  "career": "Ingeniería de Sistemas",
  "skills": ["Python"],
  "months": 4,
  "data_constraints": ["datos públicos"]
}
```

`TaskSpec`: `{request_id, research_interest, scope, constraints, unknowns, clarification_questions, retrieval_query}`. No inventar valores; si falta información esencial, marcar NEEDS_CLARIFICATION o formular propuesta condicionada.

`EvidencePack`: `{documents:[...], statistics:{...}, research_lines:[...], grounding_hints:[...], corpus_version}`. Solo identificadores y resultados obtenidos realmente.

`DraftProposal`: `{alternatives:[{title,rationale,reference_ids}], selected:{title,question,objective,methodology,data_requirements,evaluation_metrics,plan:[{activity,start_week,end_week}],reference_ids,limitations,assumptions}}`. `selected` puede ser null si evidencia insuficiente. Método y métricas se adaptan al enfoque; no forzar ML en toda tesis.

`ValidationResult`: `{status:"PASS|REVISE|INSUFFICIENT",findings:[{code,severity,field,message,reference_ids,rule_ids,action}],checks:{...}}`. Ejemplos de códigos: `REF_UNKNOWN`, `CLAIM_UNSUPPORTED`, `DATA_ACCESS_UNKNOWN`, `METHOD_MISMATCH`, `PLAN_OUT_OF_RANGE`, `METRIC_MISMATCH`, `ROLE_FORMAT`, `EMPTY_EVIDENCE`. Validación determinista + revisión LLM independiente; no declarar certeza semántica. Para datos externos no verificados, indicar condición de acceso y no asumir disponibilidad.

`RunResult`: `{run_id,request_id,status,task,evidence,draft,validation,report,metrics,limitations,trace_path}`. `report` Markdown generado desde campos validados y referencias mapeadas por código; no inventar nuevas citas. `metrics` incluye latencia, llamadas, tokens si proveedor los reporta, número de sesiones, reintentos y razón de cierre. `trace.jsonl` por ejecución: `{run_id,seq,stage,session_id,sender,receiver,event_type,summary,status,elapsed_ms}`; mensajes visibles de trabajo (no cadenas privadas de razonamiento), herramientas/errores; sin claves ni datos personales innecesarios. Guardar salida/trace aunque falle.

## 6. Stack, PoC y contingencias

- Python local: `python -m venv .venv`; Windows PowerShell puede usar `.\.venv\Scripts\python.exe -m pip ...` sin activar. Alternativa `uv venv --python 3.12` si ya lo dominan. No instalar globalmente.
- Candidato AutoGen 0.2: `python -m pip install "autogen-agentchat~=0.2"` (para backend Gemini nativo: evaluar extra `[gemini]`). Verificar `from autogen import ConversableAgent, AssistantAgent, UserProxyAgent`. No instalar simultáneamente paquetes diferentes que expongan `autogen` sin comprobar conflictos.
- Librería `camel-ai`: probar en entorno separado, comprobar RolePlaying/TaskSpecifyAgent con modelo real, luego integración y `pip check`. Si no se integra dentro de 45–60 min de prueba efectiva, no sacrificar la ruta crítica: implementar el protocolo CAMEL explícitamente sobre AutoGen y declarar que se reproducen sus mecanismos, no que se usa la librería. Si el docente exige ambas librerías, mantener ese requisito como riesgo abierto y mostrar evidencia de la incompatibilidad; intentar una adaptación mínima en un entorno compatible.
- Proveedor: consultar catálogo/precios/cuotas vigentes; elegir modelo exacto según cuenta, verificar respuesta, conversación, herramienta y JSON, congelar identificador. Usar `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` cuando aplique; `.env` excluido de Git y variables de entorno locales. No usar cookies ni sesiones de ChatGPT como API.
- Datos: primera opción repositorio UNI y/o ALICIA para tesis, OpenAlex para artículos, página institucional FIIS para líneas (la página se describe como preliminar; conservar esa condición). Probar búsqueda y extracción de 5–10 registros por fuente antes de comprometer el proceso. No inventar endpoints ni eludir bloqueos; usar metadatos accesibles y una selección manual trazable si la API falla.
- Verificar ejecución en una segunda máquina local desde un clon limpio, con el mismo Python, dependencias y configuración. La API remota no requiere GPU. No depender de rutas absolutas, archivos fuera del repo o credenciales de otra persona.
- Congelar versiones realmente instaladas de dependencias directas y, de ser necesario, transitivas relevantes en `requirements.txt`; registrar Python/OS y proveedor. Ejecutar `pip check` en el entorno virtual local; no congelar paquetes ajenos al proyecto.
- Contingencia de cuota: calcular con prueba de uso real; limitar EDA repetitiva, contexto y número de casos antes de congelar protocolo; ejecutar secuencialmente, reintentar 429 transitorio de forma acotada, registrar fallos. Fixtures solo para pruebas de lógica, claramente etiquetados. Si no hay LLM accesible no declarar el sistema multiagente validado ni sustituirlo silenciosamente por respuestas fijas.

### 6.1. Repositorio propuesto

```text
PC4_G4/
  README.md                       # inicio y comandos
  docs/PLAN_OPERATIVO.md          # fuente única de decisiones y tarjetas
  config/project.json             # I1, ratificado en A03; sin secretos
  main.py                         # I1: entrada CLI
  src/
    __init__.py
    data_engine.py                # I2: recuperación y EDA
    agents.py                     # I1: agentes y protocolo CAMEL
    pipeline.py                   # I1: orquestación y registro
    validation.py                 # I3: comprobaciones y grounding
    evaluation.py                 # I3: baseline y evaluación
  data/                           # I2; reglas de grounding a cargo de I3
    sample_documents.csv
    documents.csv
    research_lines.csv
    grounding_rules.json
    source_manifest.json
  evaluation/                     # I3: casos dev y rúbrica; holdout fuera del repositorio
    cases_dev.csv
    rubric.csv
    scores.csv
  docs/GUIA_GIT.md                # comandos para los tres integrantes
  docs/CONTROL_CALIDAD.md         # protocolo QA y criterios
  docs/REVISION_CIENTIFICA.md      # decisiones y límites de la evidencia
  tests/                           # cada integrante prueba su módulo
    fixtures/request.json          # sintético; nunca datos reales
  results/
    poc/                           # I1, I2, I3: evidencia inicial
    decisions/                     # A03 y cambios aceptados
    qa/                            # riesgos y controles de las seis fases
    runs/                          # salida y trazas reales
    figures/                       # I2 EDA; I3 evaluación
  deliverables/paper/              # I2 consolida; todos aportan
  deliverables/presentation/       # I2 consolida; todos aportan
  .github/pull_request_template.md
  requirements.txt                # I1 fija tras PoC
  .env.example
  .gitignore
```

La modularidad es interna para trabajo paralelo. `main.py` invoca `run_pipeline`, no existe una segunda implementación. El formato final local se comprueba en E04; el coordinador debe confirmar si el docente acepta módulos con un punto de entrada. Si exige archivo monolítico, preparar únicamente una exportación de entrega verificada, no una rama de desarrollo duplicada. La demostración se realiza por CLI con consultas breves y resultados/figuras ya guardados; no se ejecuta un lote experimental por defecto.

## 7. Diseño experimental mínimo

**Pregunta:** ¿cómo difieren calidad, cumplimiento de restricciones y recursos consumidos entre el asistente de agente único y el sistema multiagente, sobre el mismo corpus y casos?

- A: un agente con el mismo LLM, corpus y herramientas de recuperación; prompt con mismo objetivo y esquema de salida; realiza dos pasadas (propuesta y autorrevisión) con el mismo agente; registrar tope común de recursos, no prometer equivalencia exacta de tokens. Si la cuota obliga a usar una sola pasada, congelar esa decisión antes del holdout y declarar la limitación.
- B: sistema multiagente completo, con los mismos datos y herramientas, más colaboración y validación/grounding. Las restricciones generales y evidencia disponible deben ser equivalentes; no ocultar diferencias de implementación. Usar igual criterio de evaluación externo para ambos. No atribuir causalidad exclusiva a colaboración.
- Congelar corpus/versión, prompts, reglas, modelos/configuración, rubric y casos antes de evaluación. Reportar diferencias en presupuesto real. Objetivo 3–4 casos dev y 8–12 holdout, con tres categorías: consulta normal, ambigua/restringida y fuera de alcance o evidencia insuficiente. Repetir dos veces adicionales un subconjunto preseleccionado de dos casos por ambas configuraciones si la cuota lo permite; calcular media y dispersión solo sobre ese subconjunto. Si no hay repeticiones, declarar variabilidad no estimada; si no hay cuota, mínimo operativo 5–6 pares, declarar evaluación exploratoria y tamaño real. Los holdout no se usan para ajustar reglas. Si se cambia diseño tras ver holdout, registrar como nueva versión y no presentar los mismos casos como prueba independiente.
- Pruebas de controles aparte de comparación de calidad: inyectar referencia falsa, mensaje malformado, repetición, límite, fallo de herramienta; identificarlas como fixtures/inyección y no mezclarlas con tasa de fallos naturales.
- Casos: consultas de IA/datos/software; consulta ambigua; datos restringidos; temática fuera de corpus; metodología potencialmente inconsistente. Usar consultas inventadas por el equipo (no estudiantes reales). Para consultas ambiguas, definir antes qué significa pedir aclaración correctamente.
- Evaluar outputs A/B con orden aleatorio y sin etiquetas cuando sea posible; I2 e I3 califican independientemente la coherencia; resolver diferencias y reportar desacuerdo. No ajustar rubric tras mirar resultados. Usar datos derivados de funciones, no métricas inventadas.

| Métrica | Definición |
|---|---|
| Precision@5 | relevantes entre top 5 / 5, solo cuando se solicita k=5; si retorna menos, posiciones vacías cuentan 0; relevancia etiquetada por consulta. No atribuir diferencia a agentes si recuperación idéntica. |
| Validez bibliográfica | referencias con ID existente y enlace correcto / referencias emitidas; si 0 refs, N/A y completitud refleja ausencia cuando son exigibles |
| Fundamentación | afirmaciones bibliográficas muestreadas respaldadas por la fuente / afirmaciones evaluadas (revisión humana; abstract no demuestra todo) |
| Completitud | campos requeridos válidos / campos aplicables; no equiparar texto no vacío con validez |
| Coherencia | escala 0–2 en correspondencia pregunta/objetivo, método/datos, método/métricas, viabilidad/plazo (0 inconsistente, 1 parcial/condicionado, 2 coherente); total 0–8 |
| Corrección | hallazgos inicialmente detectados que pasan reevaluación / hallazgos detectados; N/A si ninguno; pruebas inyectadas separadas |
| Éxito | ejecuciones con criterios aplicables satisfechos / ejecuciones intentadas; registrar fallos de API y distinguir NEEDS_CLARIFICATION correcto de propuesta completa |
| Protocolo | turnos válidos sintácticamente / turnos intentados; inversiones semánticas observadas por separado |
| Latencia y recursos | latencia mediana/rango, llamadas y tokens reportados, fallos y reintentos; no estimar tokens como si fueran reales |

Criterio de aceptación de una propuesta completa: pregunta, objetivo, método, datos, métricas/criterios de evaluación, cronograma y referencias coherentes; ninguna referencia inventada, ningún error crítico de reglas y estado coherente. La decisión de limitar por evidencia insuficiente puede ser correcta y se informa aparte.

Archivos `evaluation/cases_dev.csv` y `cases_holdout.csv` (case_id, split, category, query, criterion_expected; I3 custodia el segundo fuera del repositorio público), `results/runs/` (JSONL por lote; solo publicar resultados revisados y autorizados), `evaluation/scores.csv` (case_id, system, repeat_id, category, evaluator, metric, value, reason), figuras y tabla final. Reportar denominadores, N/A, fallos y ejemplos contrastados, no solo promedios. Sin afirmaciones de significancia estadística si el tamaño y diseño no lo sustentan.

## 8. Kanban operativo para tres integrantes

**Estimaciones:** horas-persona orientativas de trabajo activo, no fechas garantizadas. Son un escenario optimista con asistencia de herramientas y experiencia previa; no incluyen toda la investigación documental, revisión, latencia ni incidencias. Si se desvía la primera hora de prueba, recortar alcance antes de comprometer la ruta crítica. Se asume que el equipo dispone de aproximadamente 8–10 h útiles por persona antes de la entrega; si dispone de menos, aplicar recortes de §10. No se conoce la hora límite ni el horario individual. Cada tarjeta tiene un dueño; los revisores no implementan de nuevo. Se inicia A01, D01 y A02 simultáneamente. A03 es una sincronización de 15–20 min, no una cuarta tarea independiente.

| ID | Dueño | Revisor | Prioridad | Depende de | h aprox. | Estado inicial |
|---|---|---|---|---|---|---|
| A01 | I1 | I3 | P0 | — | 1.0 | Ready |
| D01 | I2 | I1 | P0 | — | 0.75 | Ready |
| A02 | I3 | I2 | P0 | — | 0.75 | Ready |
| A03 | I1 coordina | Todos | P0 | A01, D01, A02 (primer resultado) | 0.25 c/u | Backlog |
| D02 | I2 | I3 | P0 | D01, A03 | 1.5 | Backlog |
| D03 | I2 | I3 | P0 | D02 | 0.75 | Backlog |
| D04 | I2 | I1 | P0 | D02, A03 | 1.25 | Backlog |
| M01 | I1 | I3 | P0 | A01, A03 | 1.5 | Backlog |
| V01 | I3 | I2 | P0 | A03 | 1.25 | Backlog |
| M02 | I1 | I2 | P0 | M01, D04, V01 | 1.5 | Backlog |
| V02 | I3 | I1 | P0 | A01, A02, A03; cierre tras D04 | 1.0 | Backlog |
| M03 | I1 | I3 | P0 | M02 | 0.75 | Backlog |
| E01 | I3 | I1 | P0 | A01, A03; cierre tras M03/D03 | 1.0 | Backlog |
| V03 | I3 | I2 | P0 | M03, V02, D04 | 1.5 | Backlog |
| E02 | I2 coordina | Todos | P0 | avances previos; cierre V03 | I2 1.5; I1/I3 0.75 c/u | Backlog |
| E03 | I2 coordina | Todos | P0 | V03, E01 | I2 0.75; I1/I3 0.25 c/u | Backlog |
| E04 | I1 coordina | Todos | P0 | E01–E03, V03 | 0.5 c/u | Backlog |

Carga estimada aproximada: I1 6.5 h + revisiones; I2 7.25 h + revisiones; I3 7.25 h + revisiones. Reservar margen por persona para correcciones y tiempos de API. El tiempo de ejecución de experimentos depende de cuotas/latencia. Los tres aportan secciones al paper desde sus tarjetas; E02 consolida, no redacta todo desde cero.

### A01 — PoC de entorno, LLM y frameworks (I1)
1. Partir del paquete de fundación entregado por el coordinador (no recrear la estructura). Crear entorno virtual, revisar `.gitignore` y `.env.example`, probar README. No editar la guía sin acuerdo. Crear rama propia.
2. Comprobar versión Python, instalar rama candidata AutoGen, probar imports. Configurar proveedor/modelo real con secreto local; ejecutar solicitud breve. Registrar modelo exacto y cuota conocida.
3. Instanciar `ConversableAgent`, `AssistantAgent`, `UserProxyAgent`; ejecutar intercambio real de dos agentes y herramienta autorizada sencilla (p. ej. contar registros de una lista de prueba); conservar resultado observable y cierre.
4. Probar CAMEL oficial por separado, verificar una díada y Task Specifier, luego compatibilidad o adaptador. Si vence timebox, activar decisión de contingencia de §6. Probar imports en el entorno local y registrar pasos para que I3 repita la PoC.
5. Registrar versiones, comandos, error exacto si falla y alternativa. Estimar llamadas consumidas por consulta y evaluar capacidad del lote.
**Entrega:** README actualizado, requirements candidato, `results/poc/I1.md` con log PoC local y decisión explícita de CAMEL/modelo.  
**Done:** respuesta real, conversación y herramienta comprobadas, runtime identificado; no marcar Done si no existe modelo accesible.  
**Desbloquea:** M01, V02, E01. Si falla API, compartir diagnóstico inmediatamente y continuar con fixtures solo para lógica.

### D01 — Viabilidad de fuentes (I2)
1. Consultar repositorio UNI/ALICIA, OpenAlex y página FIIS. Registrar fecha, URL, categoría, método permitido, campos disponibles y limitaciones.
2. Recuperar 5–10 muestras por fuente documental viable, incluyendo tesis y artículos; comprobar abstract, enlace y tipo; identificar líneas institucionales tal como se publican.
3. Elegir procedimiento de extracción reproducible (API/documentación oficial si existe, consulta manual trazable si no). No empezar con miles de PDFs.
4. Compartir `sample_documents.csv` y manifest preliminar antes de A03.
**Entrega:** `data/sample_documents.csv`, `results/poc/I2.md` con tabla de cobertura y decisión de fuente por tipo.  
**Done:** enlaces verificables, campos mínimos y al menos una ruta viable para cada tipo de información exigido; si una no existe, declararla bloqueada/parcial y activar contingencia.  
**Desbloquea:** D02; permite iniciar M01 con muestra.

### A02 — Especificación de calidad y evaluación (I3)
1. Revisar criterios de §7 y requisitos de PC4, precisar campos obligatorios y criterios aplicables.
2. Completar `evaluation/cases_dev.csv`, `evaluation/rubric.csv` y custodiar el holdout fuera del repositorio compartido hasta congelar la configuración; separar dev/holdout desde el inicio, ocultar holdout a quienes ajustan reglas en la medida viable. Preparar casos de inyección aparte.
3. Identificar reglas metodológicas de partida, distinguir fuente verificable de política de ingeniería. No inventar normativa UNI.
4. Completar criterios de éxito en tres niveles, registro de riesgos y rúbrica siguiendo `docs/CONTROL_CALIDAD.md`; revisar contratos de §5 y comunicar cambios necesarios antes de A03.
**Entrega:** `evaluation/cases_dev.csv`, `evaluation/rubric.csv`, `results/poc/I3.md`, esquema de hallazgos y reglas, decisión sobre métricas.  
**Done:** pruebas con criterio esperado medible, formatos compatibles, separación documentada.  
**Desbloquea:** V01, V02.

### A03 — Acuerdo de interfaces y corte de alcance (todos; coordina I1)
1. Revisar muestras D01, evidencia de A01 y criterios A02.
2. Ratificar nombres, firmas, tipos, ubicación y campos mínimos; confirmar modelo/runtime/estrategia CAMEL o marcar bloqueo.
3. Definir commit/branch base, metas de corpus y casos ajustadas a evidencia de cuotas; ratificar umbrales de negocio/ML/recursos de CONTROL_CALIDAD.md, presupuesto de comparación y repeticiones; definir hora interna de congelación anterior a la entrega.
4. Publicar un acuerdo breve en el issue A03 y registrar los valores acordados en `config/project.json` y `results/decisions/A03.md`. Nadie cambia interfaces unilateralmente.
**Done:** cada integrante puede trabajar con los mismos contratos y un fixture compartido. Los bloqueos no se ocultan.

### D02 — Corpus y trazabilidad (I2)
1. Obtener registros según D01. Guardar consulta/filtro, fecha, conteos y método; limitar peticiones y respetar acceso.
2. Normalizar esquema, URL, año y tipos; deduplicar, revisar colisiones, medir faltantes. No atribuir metodología sin evidencia.
3. Completar líneas y manifest. No incorporar consultas holdout ni respuestas esperadas al corpus; congelar fuente y hash antes del experimento. Revisar muestra aleatoria de registros y enlaces. Crear snapshot/version y hash.
4. Publicar archivos en rama y abrir PR; compartir un snapshot pequeño para integración antes de terminar todo el corpus.
**Entrega:** documents.csv, research_lines.csv, manifest y procedimiento reproducible.  
**Done:** carga válida, IDs únicos, registros trazables, conteos reales, campos mínimos presentes, restricciones anotadas.  
**Desbloquea:** D03/D04. Si 100–200 no son viables, priorizar corpus pequeño útil.

### D03 — EDA reproducible (I2)
1. Calcular dimensiones, tipos, faltantes y duplicados antes/después; distribución por año, categoría y tipo.
2. Generar 3–4 visualizaciones pertinentes con Matplotlib/Seaborn; rotular denominador y fuente; no inferir tendencias poblacionales de una muestra de conveniencia.
3. Exportar CSV/JSON de métricas y PNG; preparar texto breve para materiales/resultados.
**Entrega:** funciones EDA, figuras y tabla de calidad.  
**Done:** gráficos reproducibles desde snapshot; totales coinciden con dataset; sin valores simulados.  
**Desbloquea:** demo local, paper y slides.

### D04 — Motor de recuperación (I2)
1. Implementar normalización de texto y vectorización TF-IDF de título + abstract + keywords. Ajustar vocabulario/IDF solo con corpus de referencia congelado; transformar consultas sin reajustar el vectorizador. Documentar tokenización, parámetros y tratamiento de español/inglés. Si se usan traducciones, identificarlas; no fingir recuperación semántica multilingüe.
2. Calcular similitud coseno, ordenar resultados de forma determinista (desempate por ID) y excluir score cero. Recuperar top k y devolver estructura pactada.
3. Implementar `get_document`, `topic_stats`, `corpus_stats`; guardar evidencia de consulta, filtros y denominador.
4. Probar corpus pequeño, consulta normal, vacía, fuera de vocabulario, k mayor que corpus, IDs inválidos y duplicados.
**Entrega:** `data_engine.py`, tests y ejemplo de consulta real.  
**Done:** firma estable, resultado calculado y verificable, manejo de casos límite; I1 puede consumirlo sin modificar lógica.  
**Desbloquea:** M02/V03. No invertir tiempo en embeddings adicionales.

### M01 — Walking skeleton y díada CAMEL (I1)
1. Crear Task Specifier con prompt inicial, Coordinator y Data Analyst con roles y gramática; instanciar agentes AutoGen reales.
2. Implementar sesión bilateral con 1–3 pares de turnos, evidencia estructurada, validación de formato, límites y marcador local.
3. Usar inicialmente el fixture de A03 para atravesar las interfaces; después sustituir por D04 sin reescribir flujo. Loguear mensajes y transiciones. No fabricar métricas de producción.
4. Si se utiliza librería CAMEL, envolver el intercambio de manera que la orquestación AutoGen sea real y documentar qué implementación realiza cada rol.
**Entrega:** `agents.py`, sesión mínima en `pipeline.py`, transcript y tests de formato.  
**Done:** al menos dos turnos de cooperación real cuando la tarea lo necesita, TaskSpec y cierre local; herramienta de PoC funcional; error de formato se detecta.  
**Desbloquea:** M02.

### V01 — Validación y grounding (I3)
1. Construir reglas de inicio y corrección con ID/fuente y condiciones aplicables; reutilizar fuentes institucionales de I2 cuando estén disponibles. No exigir como norma universal una condición de un solo método.
2. Implementar validación de IDs, campos, cronograma y restricciones; devolver hallazgos con severidad/acción. Preparar revisión metodológica por LLM mediante contrato con I1.
3. Implementar `grounding_hints` como recuperación dirigida de reglas y evidencia por hallazgo; diferenciar `DATA_ACCESS_UNKNOWN` de inexistencia de datos.
4. Testear referencia falsa, método incompatible, ausencia de fuente, plazo inválido y salida coherente.
**Entrega:** `validation.py`, grounding_rules.json y tests.  
**Done:** errores inyectados se rechazan de manera observable y devuelven guía accionable; aprobación no depende solo de palabra del LLM.  
**Desbloquea:** M02.

### M02 — Integración funcional de seis roles (I1)
1. Integrar Data Analyst con D04 y proxy/dispatcher real. Agregar Grounding, Validation y Report Generator como agentes con intercambios observables; usar funciones V01 para controles.
2. Ejecutar grounding preventivo, díada, auditoría, una corrección acotada si aplica, generación del informe y revisión de integridad.
3. Propagar errores y estado; reiniciar sesión correctiva con task, evidence, draft y findings (sin mezclar historiales). Report Generator no introduce fuentes nuevas.
4. Probar una consulta normal y una que active validación/grounding. Guardar traces.
**Entrega:** `run_pipeline`, CLI y ejemplo real; seis agentes identificables, proxy y herramientas.  
**Done:** ejecución extremo a extremo con evidencia real; informe normal y rama de rechazo/revisión demostrables. Si la corrección falla, estado parcial explícito.  
**Desbloquea:** M03, integración E01.

### V02 — Baseline y pruebas de control (I3)
1. Implementar `run_baseline` con mismo modelo, datos, objetivo y formato de salida; una propuesta y una autorrevisión con el mismo agente, sin roles especializados. A03 congela límites de recursos comunes y define la reducción a una pasada si la cuota no permite dos.
2. Construir tests de parser, estado, límite, referencia y fallo de herramienta con fixtures. Usar casos dev para ajustar, congelar holdout.
3. Preparar recolector de métricas y revisión ciega/pareada. Verificar manejo de N/A y ejecuciones fallidas.
**Entrega:** `evaluation.py`, tests y protocolo de comparación.  
**Done:** baseline real sobre al menos un caso dev, evaluador externo común, resultados exportables.  
**Desbloquea:** V03.

### M03 — Estabilización y control de recursos (I1)
1. Asegurar límites de llamadas/sesiones, timeout, errores de proveedor y no repetición; verificar transiciones y logs sin secretos.
2. Probar flujo exitoso, evidencia insuficiente y fallo controlado (inyectado, si corresponde). Revisar que todos los roles tengan aportes observables.
3. Congelar commit, prompt, modelo y configuración para V03; publicar changelog si modifica interfaces.
**Entrega:** versión candidata, logs y tests pasando.  
**Done:** no hay bucle infinito ni aprobación falsa de un resultado rechazado; versión reproducible.  
**Desbloquea:** V03 y cierre de E01.

### E01 — Demostración y ejecución local reproducible (I3; I1 revisa)
1. Preparar `docs/DEMO_LOCAL.md` con instrucciones de instalación, configuración segura, prueba de entorno y comandos. A01 proporciona versiones; no instalar otro stack.
2. Añadir comandos para EDA (D03), consulta normal, caso de falta de evidencia, caso de corrección y lectura de figuras/trazas guardadas. I1 implementa CLI `main.py`; I3 no duplica ese código. Sin GUI obligatoria ni notebook.
3. Probar con el mismo código integrado, configuración y SHA. Un caso breve en vivo; las evidencias previas se etiquetan como tales. El lote se ejecuta por comando explícito de evaluación, no automáticamente.
4. En una segunda máquina local, clonar desde cero, instalar dependencias y reproducir una consulta con clave propia. Registrar comandos y salidas redacted en `results/qa/local_smoke.md`.
**Entrega:** guía de demo y evidencia local, sin secretos.  
**Done:** otro integrante reproduce CLI y abre los resultados sin archivos privados del autor; si la API falla, registrar el fallo y ensayar con evidencia previa identificada.
**Desbloquea:** E03/E04.

### V03 — Experimento final (I3; I2 coevalúa)
1. Congelar conjunto y versión. Ejecutar A/B sobre mismas consultas, preservar fallos, no repetir selectivamente los casos favorables. Aplicar repeticiones preseleccionadas de §7 según presupuesto ratificado; registrar repeat_id. No adaptar prompts a holdout.
2. Capturar latencia, llamadas/tokens disponibles, referencias y logs. Desglosar por categoría de consulta con denominadores; informar media/rango y, si hay repeticiones, dispersión del subconjunto. Evaluar outputs por rubric; I2 e I3 califican de manera independiente donde sea viable.
3. Calcular métricas y tablas comparativas, denominadores, N/A, límites y ejemplos de errores. Generar 2–3 gráficos reales.
4. Si hay escasez de cuota, aplicar tamaño mínimo previsto y reportar alcance. No rellenar valores.
**Entrega:** results/, scores, figuras, resultados y discusión preliminar.  
**Done:** cada cifra se rastrea a una ejecución o calificación; versiones coinciden, baseline justo, fallos incluidos.  
**Desbloquea:** cierre paper y slides.

### E02 — Paper LACCEI (I2 consolida, todos redactan)
1. Conseguir plantilla LACCEI-2025; verificar 9–10 páginas y referencias IEEE. Preparar esqueleto desde el primer bloque.
2. I1 redacta arquitectura/métodos; I2 introducción, corpus, EDA; I3 evaluación/limitaciones; los tres revisan estado del arte con papers primarios.
3. Insertar resultados reales V03, figuras legibles, métricas con denominadores y discusión de fallos. Redactar resumen y conclusiones al final.
4. Verificar citas primarias y consistencia de cifras; no citar NotebookLM como fuente científica ni copiar interpretaciones no comprobadas.
**Entrega:** paper PDF y editable.  
**Done:** estructura indicada por PC4, longitud y plantilla comprobadas, referencias IEEE, sin resultados hipotéticos presentados como reales.

### E03 — Presentación y ensayo (I2 consolida; todos)
1. Ocho apartados del profesor: introducción, problema, objetivos, marco teórico, metodología, materiales/métodos, resultados, conclusiones/recomendaciones.
2. I1 explica agentes y demo; I2 presenta problema/datos/EDA; I3 evaluación/limitaciones. Ajustar a duración asignada si se conoce.
3. Preparar capturas/traces de una ejecución real como contingencia ante caída de red, indicando que son evidencias previas. No mostrar replay como llamada en vivo.
**Entrega:** slides, guion y demo ensayada.  
**Done:** todos saben explicar AutoGen/CAMEL, analítica, aporte y limitaciones; figuras coinciden con paper.

### E04 — Auditoría de entrega (I1 coordina, todos)
1. Clonar release en entorno local limpio y verificar instalación, CLI, pruebas y dependencias. I2 o I3 realiza prueba cruzada.
2. Revisar archivos y ausencia de claves, permisos de datos, enlaces, logs, README y resultados. Verificar SHA de la entrega y correspondencia con las evidencias.
3. Confirmar formato de entrega con docente; empaquetar solo lo requerido. Guardar release/tag y copias.
4. Revisar matriz §1.1 y marcar cada requisito con evidencia o limitación honesta.
**Done:** artefactos disponibles y reproducibles, paper y slides finales, demostración ensayada, entrega efectuada por el equipo (no marcar enviada antes de confirmar).

## 9. Secuencia de ejecución y sincronización

| Bloque | I1 | I2 | I3 | Puerta de salida |
|---|---|---|---|---|
| Inmediato, primera hora útil | A01 | D01 | A02 | Modelo/entorno, muestras, criterios iniciales |
| Sincronización corta | A03 | A03 | A03 | Contratos y plan acordados |
| Lunes, construcción paralela | M01 | D02 → D04 (D03 en cuanto snapshot) | V01 → V02 | Componentes probados y skeleton |
| Lunes, integración | M02 → M03 | D03 y apoyo a integración | E01, tests y apoyo | Flujo real completo y demo local reproducible |
| Antes del martes/entrega | prueba final, sección paper | EDA + coevaluación + E02/E03 | V03 + cierre E01 | Resultados reales y artefactos |
| Último bloque | E04 | E04 | E04 | Paquete verificado y ensayo |

Orden importante: D04 antes de pulir visualizaciones si I1 está bloqueado; V01 entrega primero comprobaciones deterministas para que M02 no espere. E02 empieza desde el primer bloque con las secciones sin resultados. E03 puede preparar estructura antes de V03; nunca rellenar cifras de ejemplo como resultados.

**Ruta crítica:** A01/A03 → M01 y D04/V01 → M02 → M03 → V03 → cierre E02/E03 → E04. Reservar como mínimo el último bloque de trabajo para verificación, no para incorporar nuevas funcionalidades.

## 10. Contingencias y reducción de alcance

Prioridad P0: seis roles, herramientas Python reales, CAMEL observable, grounding preventivo/correctivo, trazabilidad, evaluación mínima, entrega. Si el tiempo o cuotas son menores a lo supuesto:
1. Reducir cantidad de documentos, no categorías de fuente ni trazabilidad; reportar cobertura.
2. Reducir alternativas a una propuesta sólida, no eliminar tema/metodología/plan.
3. Usar CLI, sin widgets ni interfaz web.
4. Limitar casos holdout a 5–6 pares si es necesario y reportar exploratorio; mantener separación dev/holdout.
5. Eliminar experimentos adicionales, no la comparación mínima ni pruebas de fallos.
6. Evitar exportadores sofisticados, dashboards, agentes extra y personalización de interfaz.

Si faltan datos, no inventarlos. Si no se obtiene LLM real, no presentar mocks como funcionamiento. Si CAMEL oficial falla, aplicar contingencia explícita (§6). Si falla la demo en otra máquina, corregir entorno/configuración y conservar evidencia real previa como contingencia. Mantener main.py, README y requirements como entrega técnica local.

## 11. Coordinación Git (sin sobreingeniería)

**Guía obligatoria de comandos y workflow:** [GUIA_GIT.md](GUIA_GIT.md). Cada miembro debe seguirla desde la clonación hasta el merge; no hacer commits directos a main.

- `main` protegida por acuerdo de equipo (protección técnica si está disponible); una rama breve por tarjeta según docs/GUIA_GIT.md. Commits pequeños con ID de tarjeta.
- Cada dueño modifica sus módulos. Cambios de interfaces se anuncian antes de merge. PR con qué cambió, cómo probar y evidencia. Revisión rápida de un compañero; evitar un único gran merge el martes.
- No versionar `.env`, claves, cachés, entornos virtuales, logs sensibles, casos reservados ni documentos de terceros sin autorización. Mantener holdout fuera del repositorio público y evitar acceso prematuro por quienes ajustan prompts. Incluir solo datos y resultados autorizados o indicar un mecanismo de acceso permitido.
- Fijar release `pc4-final` (o commit SHA). El clon local y el ZIP de entrega se obtienen de ese mismo commit. No asumir acceso de todos a un Drive privado.
- Al reportar un bloqueo: ID, comando/acción, mensaje exacto, qué probaste, alternativa y dependencia afectada. Al cerrar: enlace a commit/artefacto, prueba ejecutada, resultado.

## 12. Fuentes de consulta y decisiones pendientes

Fuentes primarias para fundamentación (verificar páginas y citas exactas en las versiones v2 cargadas en NotebookLM):
- Wu et al., AutoGen: https://arxiv.org/abs/2308.08155v2
- Li et al., CAMEL: https://arxiv.org/abs/2303.17760v2
- Studer et al., CRISP-ML(Q): https://doi.org/10.3390/make3020020
- Enunciado PC4, disponible en el canal oficial del curso: asignación Grupo 4 p. 2, arquitectura pp. 3–6, entregables pp. 7–8.
- Documentación AutoGen 0.2: https://microsoft.github.io/autogen/0.2/docs/ ; herramientas: https://microsoft.github.io/autogen/0.2/docs/notebooks/agentchat_function_call_currency_calculator/ ; Gemini: https://microsoft.github.io/autogen/0.2/docs/topics/non-openai-models/cloud-gemini/
- CAMEL: https://github.com/camel-ai/camel (RolePlaying y Task Specifier; comprobar versión real)
- Gemini precios: https://ai.google.dev/gemini-api/docs/pricing
- Fuentes candidatas: https://repositorio.uni.edu.pe/ ; https://alicia.concytec.gob.pe/ ; https://openalex.org/ ; https://www.fiis.uni.edu.pe/lineas-de-investigacion

**Revisión de fuentes:** [REVISION_CIENTIFICA.md](REVISION_CIENTIFICA.md).

**Pendientes de validación real:** acceso a API/modelo y cuotas, compatibilidad de ambas librerías, calidad/accesibilidad de fuentes, tamaño final de corpus y evaluación, hora límite y formato docente. No se han ejecutado PoC ni experimentos en el entorno del equipo. Los límites de sesiones, campos, tamaños, horas y responsables son propuestas operativas, no requisitos del profesor ni garantías.

**Arranque tras autorización del coordinador:** I1 abre repo y ejecuta A01, I2 toma D01 e I3 toma A02. Comparten resultados en A03 y comienzan la implementación sin esperar nuevas rondas generales con NotebookLM.


## 13. CRISP-ML(Q) aplicado: puertas de calidad y gestión de riesgos

**Especificación operativa:** [CONTROL_CALIDAD.md](CONTROL_CALIDAD.md). Las puertas sintetizan riesgo, control, prueba, evidencia y riesgo residual; una casilla marcada no basta. Las actividades no aplicables se justifican.

Fuente: Studer et al. (2021), *Towards CRISP-ML(Q)*, DOI 10.3390/make3020020, secciones 3 y 4, Tabla 1 y figura del enfoque QA. El trabajo combina comprensión del negocio/datos, preparación, modelado, evaluación, despliegue y mantenimiento; en cada tarea propone definir objetivos/restricciones, identificar riesgos y escoger controles. La matriz siguiente es nuestra adaptación, no un listado literal de requisitos del paper. No hay entrenamiento de un LLM; se modela la recuperación textual y se diseña/configura la aplicación basada en LLM. No inventar fases de entrenamiento o vigilancia productiva.

| Puerta | Evidencia verificable | Quién produce / revisa | Criterio de salida |
|---|---|---|---|
| Q1: comprensión | `results/poc/I1.md`, I2.md, I3.md, acuerdo A03 | I1/I2/I3, revisión conjunta | Requisitos trazados, fuente de cada tipo viable o limitación, modelo probado o bloqueo explícito, contratos fijados |
| Q2: datos | corpus, manifest, líneas, figuras EDA | I2 / I3 | IDs únicos, campos obligatorios completos, trazabilidad; faltantes medidos, deduplicación y muestreo registrados |
| Q3: modelado | módulos, pruebas, trazas dev, configuración | I1+I2+I3 / revisor de cada tarjeta | Seis roles observables, herramienta real, díada delimitada, corrección/fallo controlado, datos y reglas verificados |
| Q4: evaluación | versiones congeladas, casos, resultados, scores | I3 / I2 e I1 | Comparación pareada, sin ajuste con holdout, métricas calculadas, denominadores y fallos reportados |
| Q5: despliegue | CLI local, requirements, release | I1+I3 / I2 | Clon limpio reproduce demo, ningún secreto en Git, misma versión de código y dependencias |
| Q6: monitoreo | trazas, guía de recuperación, registro de defectos | I1+I3 / I2 | Se identifican timeout, límites, error de API, falta de evidencia; recuperación y límites documentados; no afirmar monitorización productiva |

### 13.1. Registro de riesgos

`results/qa/risks.csv` inicializa riesgos con responsable y control. Severidad/probabilidad A/M/B son estimaciones de planificación; A03 las ajusta según evidencia. Si queda riesgo alto sin control, informar bloqueo o limitar alcance; no aprobarlo silenciosamente. Los umbrales propuestos en CONTROL_CALIDAD.md son metas de ingeniería que se ratifican en A03 antes del holdout, no requisitos del profesor ni resultados garantizados. Un objetivo no alcanzado se informa; no se cambia retrospectivamente para aprobar. Los criterios estructurales críticos sí deben cumplirse para declarar SUCCESS.

Controles imprescindibles: evidencia bibliográfica válida por identificador; ninguna afirmación de disponibilidad de datos privados sin confirmación; ninguna ejecución libre de código LLM; límites de sesiones/llamadas; roles verificados; prueba de entorno limpio; conjunto de evaluación custodiado antes de congelación; no filtrar credenciales. Las métricas de calidad se separan de métricas de funcionamiento.

### 13.2. Congelación experimental y mantenimiento

I3 guarda holdout fuera del repositorio público desde A02. I1 e I2 desarrollan con `cases_dev.csv` y fixtures sintéticos. Antes de V03 registrar SHA, versión de corpus (hash), modelo, prompts, reglas, parámetros, rúbrica y fecha en `results/decisions/freeze.json`. I3 ejecuta holdout sin cambiar configuración. Publicar solo métricas, salidas y evidencia revisadas y autorizadas, sin revelar casos reservados. Si se corrige una falla después de ver holdout, registrar como versión nueva y no presentar una reevaluación sobre los mismos casos como independiente. Si no hay nuevos casos, informar que la reevaluación es exploratoria.

I1 registra límites y fallos reales; I3 clasifica anomalías; I2 identifica cambios del corpus/fuentes. El proyecto académico no implementa un servicio continuo: la fase 6 queda demostrada mediante trazabilidad, diagnóstico y procedimiento de actualización/reprueba. El trabajo no declara cumplimiento industrial ni despliegue institucional.

## 14. Guía de arranque y propiedad de archivos

La fundación se publica en el [repositorio público](https://github.com/KiritoHyrules/thesisagent); el coordinador asigna I1/I2/I3 a cuentas reales cuando las confirme. Cada integrante empieza leyendo README, §§1–5 y su tarjeta. Las carpetas y archivos vacíos son plantillas, no resultados. No se ha instalado un LLM ni seleccionado dependencias finales en esta fundación. Las firmas de código son stubs deliberados, lanzan `NotImplementedError`; no simulan éxito. El test de fundación solo comprueba estructura y formatos iniciales.

| Propietario | Puede modificar sin acuerdo adicional | Requiere coordinación |
|---|---|---|
| I1 | `src/agents.py`, `src/pipeline.py`, `main.py`, dependencias, config tras A03 | cambios a contrato y a instrucciones de demo (I3) |
| I2 | `src/data_engine.py`, corpus, líneas, manifest, gráficos EDA | cambios a esquema CSV y función pública; reglas son I3 |
| I3 | `src/validation.py`, `src/evaluation.py`, `data/grounding_rules.json`, `evaluation/`, guía demo local, gráficos evaluación | cambios a contrato de RunResult y decisiones del flujo |
| Cada uno | `tests/test_<su_componente>.py`, evidencias propias y aporte paper | guía central y archivos compartidos solo vía PR acordado |

Usar ramas cortas por tarjeta (ej. `i1/a01-poc`, `i2/d01-sources`, `i3/a02-quality`). Todas parten de main actualizado. I1 coordina merges, el dueño revisa su sección y otro integrante verifica. Ejemplo: `git switch main`, `git pull --ff-only`, `git switch -c i2/d01-sources`. No hacer force push ni subir llaves. Para actualizar antes del PR: `git fetch origin`, `git merge origin/main`; resolver conflictos con el dueño. PR con ID, comandos, evidencia y qué desbloquea; Done únicamente después de revisión y merge.

`docs/ISSUES.csv` y la tabla de §8 son referencias de arranque, no estados vigentes ni una orden de volver a crear los issues. Sigue el único flujo de estados de §3. Cualquier actualización del plan se hace mediante PR; no modificar contratos por chat sin registrarlo.

**Regla de cierre:** antes de programar más, verificar A01/D01/A02 en paralelo. A03 no bloquea la investigación de fuentes ni la preparación de pruebas, pero sí cambios definitivos de interfaces. En cuanto haya una muestra, I2 entrega D04 mínimo e I3 V01 determinista para desbloquear M02; los gráficos se completan después. El equipo no espera a NotebookLM para ejecutar estas tareas. La revisión CRISP-ML(Q) ya está incorporada en V3. Esta fundación se publica solo cuando el coordinador ratifique la versión; no se ha autorizado todavía el inicio del equipo.
