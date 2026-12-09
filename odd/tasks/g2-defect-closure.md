# Cierre de defectos G2 — ThesisAgent AI v1.8

Objetivo: corregir los defectos concretos revelados por el run real `b8a2418b803e42a4a619f9881d0d5d4e` (PARTIAL/REVISE) sin expandir el proyecto, sin tocar corpus/holdout/V03/notebook y sin consumir Gemini. Rama `feat/final-product`; entrega en PR #32 (sin merge ni G4). Runner: `python -m unittest`.

## Specs

- **S1 (restricciones).** Las restricciones explícitas en lenguaje natural (4 meses, S/0, datos públicos abiertos) deben llegar a `TaskSpec.constraints`; distinguir declarado/desconocido/inferido; preservar `budget=0`; resolver conflictos formulario-texto de forma transparente; no inventar restricciones. `plan_within_months` debe calcularse cuando `months` existe.
- **S2 (evidencia).** Distinguir coincidencia léxica, disponibilidad de contenido, pertinencia temática y utilidad metodológica; no presentar IDs como verificación científica; condicionar la propuesta cuando no hay contenido inspeccionable; no ampliar el corpus.
- **S3 (grounding correctivo).** Transferir los hallazgos iniciales (código, severidad, mensaje, acción) a S2; explicar por qué hay 0 hints; conservar REVISE/PARTIAL si no hay datos; no inventar reglas ni forzar PASS.
- **S4 (resumen).** Resumen centrado en propuesta, viabilidad, riesgos y siguientes acciones; métricas de API/telemetría solo en Actividad; sin duplicación ni estados ambiguos.
- **S5 (propuesta).** Título, pregunta, objetivo, metodología y requisitos en secciones diferenciadas; alternativas con razones, supuestos y limitaciones; cronograma como tabla real; referencias resueltas con título/autor/año/enlace; scores con precisión visual y JSON intacto.
- **S6 (informe/validación).** Informe Markdown legible sin sintaxis innecesaria; validaciones en español con severidad, problema y acción; separar validación determinista de auditoría semántica.
- **S7 (PARTIAL).** Explicar PARTIAL y ofrecer continuación útil; habilitar reintento explícito solo con nuevas precisiones; no repetir automáticamente.
- **S8 (regresión real).** Usar el run real como fixture de presentación etiquetado, sin modificar originales; pruebas offline con DEV01 y variantes; inspección visual con completo/parcial/error.
- **S9 (entrega).** Reconstruir monolito/distribución, actualizar manifiestos/hashes, publicar en PR #32, dejar `.venv` listo; no merge ni G4.

## Tasks

- [x] T1. Fixture del run real (copia etiquetada) y auditoría.
- [x] T2. `src/constraints.py` + normalización en TaskSpecifier + validación y pruebas DEV01.
- [x] T3. Suficiencia de evidencia (contenido, autores, advertencia determinista) y pruebas.
- [x] T4. Transferencia de hallazgos a S2 y trazabilidad del grounding correctivo.
- [x] T5. UI Resumen (propuesta/viabilidad/riesgos/acciones) y telemetría en Actividad.
- [x] T6. UI Propuesta (secciones, alternativas, cronograma, referencias, scores).
- [x] T7. Informe Markdown legible, validación en español y distinción determinista/semántica; PARTIAL y reintento.
- [x] T8. Pruebas offline nuevas/actualizadas y capturas reales.
- [x] T9. Rebuild monolito/distribución, hashes/manifiestos, docs, PR #32 y `.venv`.

## Log

- L1 (solicitud, verbatim resumida): «Cierre focalizado de defectos concretos revelados por la aceptación real, no una nueva fase de expansión… auditar el run real… corregir restricciones de lenguaje natural… suficiencia de evidencia… grounding correctivo… resumen centrado en propuesta… cronograma real… referencias resueltas… validaciones en español… PARTIAL y continuación… usar el run real como fixture… no consumir Gemini… reconstruir distribución y monolito… PR #32… no merge ni G4».
- L2: Run real auditado: `constraints={months:null,budget:null,data_access:null,data_constraints:[]}`; 5 documentos con `abstract=null`; validación inicial 3 hallazgos (1 CRITICAL) y grounding correctivo 0 hints; S2 recibió solo códigos, no acciones; informe imprime el cronograma como `dict` de Python.
- L3: Causa raíz de restricciones: `specify_task` sobrescribe `constraints` con `request.get(...)` y el esquema del TaskSpecifier no incluye constraints; el formulario estaba vacío y las restricciones solo vivían en el texto/scope.
- L4 (2026-12-08): P0/P1 implementados y verificados. Restricciones normalizadas con fuentes/conflictos; contenido de evidencia y advertencias; transferencia de hallazgos a S2; resumen/propuesta/tablas/informe/validación en español; fixture real etiquetado y 20 capturas. Regresión 291/241/110. Distribución desde `89731a7`: monolito `07f5271c…` (11 756 líneas), app `fc8351bb…` (263 103 B), académico `f0e5150b…`, manifiesto 59. `.venv` de la distribución preparado. G2 favorable funcional; G4 pendiente; sin merge.
- L5 (2026-12-08): cierre definitivo. Identificadores D/L separados (REF_UNKNOWN solo documentos, LINE_ID_AS_REFERENCE/LINE_ID_UNKNOWN, K con alcance documental y de líneas); hallazgos semánticos iniciales preservados como pending con SEMANTIC_REVIEW_PENDING cuando S2 no concluye. Fixture v1.8 a2b015b9 preservado. Regresión 300/250/110. Distribución desde 4e55dc2: monolito 4dff6e9d (12 073 líneas), app 947a76c6 (266 682 B), académico 9597dea9, manifiesto 60. G2 favorable; G4 pendiente; sin merge.
