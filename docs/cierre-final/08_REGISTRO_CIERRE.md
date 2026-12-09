# 08 · Registro operativo y evidencias (completar durante la ejecución)

> **Ejecución v1.6 (Flash + MCP):** Única bitácora de trabajo. Usar el bloque RESUME al inicio (actualizarlo al terminar una microtarea y antes de cerrar sesión o compactar). No sobrescribir historial previo al importar. La ruta es estática; las evidencias y estados reales se mantienen aquí y en 01 según sus responsabilidades. No persistir texto privado, API keys ni logs completos. Engram es auxiliar: registrar descubrimientos selectivos según 13, nunca estados paralelos ni material reservado.

**Estado inicial:** pendiente de inventario local. No completar resultados por anticipado. Mantener este archivo actualizado en rama de cierre; no incluir secretos ni consultas reservadas. Logs extensos redactados en ruta local, citar su hash/ruta autorizada. Si se usa el tablero histórico, enlazar los IDs CF a sus tarjetas E01/E04 y actualizar allí estado macro; no duplicar estados incompatibles.

## RESUME — actualizar en cada microtarea (máximo 15 líneas)

- Tarjeta activa / microtarea: cierre técnico v1.8; G4 aceptado como prototipo académico; integración PR #32 autorizada
- Última microtarea verificada: IDs documentales vs líneas, control K con alcance explícito y hallazgos semánticos pendientes cuando S2 no concluye; fixtures v1.7/v1.8
- HEAD de trabajo: rama `feat/final-product`; checkpoint `4e55dc2` (push y PR #32)
- Contrato / IDs aplicables: G2/O11 favorable funcional, G3/N12/O13 reconciliado, G4/O14 aceptado con limitaciones, U/O de 05
- Último comando y resultado real: modular `Ran 300 tests` OK (1 skip DPAPI); monolito `250 ran, 0 failures, 0 errors, 2 skipped`; paquete `Ran 110 tests` OK (1 skip fixture); 26 capturas en `results/qa/ui/`
- Evidencia sanitizada (ruta y versión): `results/qa/ui/*.png`, `tests/fixtures/g2_run_v17/`, `tests/fixtures/g2_run_v18/`
- Siguiente acción exacta: fusionar PR #32 conservando el historial y verificar `main`; no desarrollar más
- Bloqueo / acción humana / trabajo independiente habilitado: ninguno para integrar; entrega y sustentación quedan en manos de Alex
- G0/G1/G2/G3/G4: G0 PASS; G1 PASS offline; G2 favorable como demo funcional (PARTIAL/REVISE); G3 local PASS y Colab reconciliado; G4 ACEPTADO como prototipo académico con limitaciones

Los estados de 01 son de tarjetas; el puntero no añade un tablero. Cambiar solo lo demostrado. Al reanudar verificar HEAD/diff y el último artefacto; no repetir inventario ni suites ya válidas si no hubo cambios relevantes.

## Inventario G0

| Campo | Valor real |
|---|---|
| Fecha/hora/zona | 2026-12-08, America/Lima (UTC-05:00) |
| Raíz repo / rama / HEAD / tree | `C:\Users\alexa\Desktop\Ciclo 26-1\Analitica de Datos\PC4\thesisagent`; `feat/final-product` (creada desde `origin/main`); HEAD `30a0c915c80aba1d8f6b3fb1b07655c5a4215e7b`; tree `32770c29ad9795577362f176df48900f9b23adf3` |
| Estado worktree y archivos locales preservados | Sin cambios destructivos. Untracked preservados: `.atl/`, `Demo_ThesisAgent/`, `Demo_ThesisAgent.zip`. Sin `.env`. Ramas locales conservadas, incluida `docs/final-laccei-paper` (3 commits sin push). |
| Ruta distribución monolítica y hash inicial | `PC4\delivery\technical-package\ThesisAgentAI`; `main.py` 292 455 bytes, 7 158 líneas, SHA-256 `b2375efd803c5d8f0c2cfe5c6a11acb00956d76bc2bf0fc3ac2d108e16a6f6bc` |
| Generador/exportación y paridad | `PC4\delivery\e04-staging\tools\build_monolith.py` (18 049 bytes). `build_report.json`: `code_sha` 30a0c91 = HEAD real, `tree_sha` 32770c29 = tree real. Los `tests/` del paquete son idénticos a `tests/` del repo salvo finales de línea CRLF/LF (diff 174/174 solo EOL). No hay dos implementaciones divergentes: una fuente modular y un derivado mecánico. |
| Corpus hash | `ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba` — coincide con el valor del mandato |
| PR #31 estado/head, evidencia usada | Abierto, no fusionado, no modificado. Head `c20c44385be26ca07691950d0cbcbc5b1ae7c2c9`, base `main`. Coincide con el mandato. |
| Python y versiones reales | Global `Python 3.15.2`; `uv 0.13.9`; repo `.venv` creado con CPython `3.12.16` (semilla pip) e instalado `requirements-common.lock.txt`; `pip check` → `No broken requirements found`. |
| MCP dev: CodeGraph (raíz/índice), Context7 (herramientas/versión), Engram (proyecto/hooks); fallback | CodeGraph: herramienta MCP expuesta, **sin `.codegraph/` en la raíz** → NO INDEX; no se inicializa (13 §2: autorización y privacidad) → búsqueda local `Select-String`/lectura directa. Context7: `resolve-library-id` y `query-docs` expuestas → DISPONIBLE (sin lookup de prueba). Engram: `mem_current_project` → `thesisagent`, `git_remote`, cwd coincide → DISPONIBLE. Ninguno es dependencia del producto. |
| Demos/diagnósticos/trazas disponibles | Solo las dos nombradas: `resultados/demo-20261201-194638.json` (NEEDS_CLARIFICATION, 2 llamadas, 470 tokens, 0 sesiones, traza 38 108 ms) y `demo-20261201-195055.json` (PARTIAL/`task_spec_missing`, `diagnostic.stage=task_specification_decode`, `ValueError`, HTTP 200, 1 llamada, 533 tokens, 3.328 s), más `trace-demo-01.jsonl` (8 eventos) y `resultados/verificacion-*.json`. |
| Notebook existente (si alguno) | No existía en CF-01; creado y ejecutado en CF-05 (`notebooks/`). |
| Estado Kanban histórico relevante | CF-01 Ready (01 §3). CF-02–CF-08 Backlog. `PR #31` bloqueado para fusión, no para lectura. |

**Enunciado PC4.** `PC4.pdf` no está en el repositorio; se localizó en `C:\Users\alexa\Downloads\PC4.pdf` (8 páginas) y se extrajo su texto localmente con `pypdf`. Entregable 3 exige `main.py` único, `README.md` (descripción, fases, pasos) y `requirements.txt`; arquitectura mínima de 6 agentes nombrados. No se copió al repositorio.

**Brechas confirmadas en CF-01 (entrada a CF-02/03):** el CLI modular envía `career=None`, `months=None`, `skills=[]`, `data_constraints=[]` y no propaga `budget`, `hardware` ni `data_access`; el `TaskSpec` resultante conserva `constraints` nulos, coherente con la demo 195055. El segundo fallo es de decodificación del `TaskSpec` (`ValueError`, HTTP 200), no de red. La distribución no incluye GUI ni notebook.


## Registro por tarjeta (copiar bloque por ejecución)

```
CF-ID:
Estado: Ready / In progress / Review / Done (+ Blocked si aplica)
Inicio / fin reales:
Dependencias verificadas:
Archivos consultados y versión:
Causa demostrada / incertidumbre:
Cambios mínimos realizados:
Comando de prueba:
Resultado real / número de pruebas / versión:
Ruta de artefacto y hash si aplica:
Criterios de 05 cubiertos:
Riesgo o limitación pendiente:
Siguiente acción / responsable:
```

### CF-01.1 — Inventario seguro y versión (Done)
- **Estado:** Done (G0). Inicio/fin reales: 2026-12-08.
- **Dependencias verificadas:** repo real, `origin/main`, PR #31, distribución y generador localizados.
- **Archivos consultados:** `PC4.pdf` (pp. 1–8, extracción local), `results/decisions/A03.md`, `results/poc/M01.md`, `build_report.json`, `evidencia/VERIFICACION_ENTREGA.md`, `src/*.py`, `tests/*`, `config/project.json`, las dos demos y `trace-demo-01.jsonl`.
- **Causa demostrada:** CLI modular envía campos vacíos y no propaga `months`/restricciones; el segundo fallo es `ValueError` de decodificación del `TaskSpec` con HTTP 200.
- **Cambios mínimos:** importación de `docs/cierre-final/` (27 archivos) y fusión de `AGENTS_FRAGMENTO.md` en `AGENTS.md`. Sin cambios de código en CF-01.
- **Comando de prueba:** `python docs/cierre-final/ejecucion/foco.py check` → `OK documental: 28 microtareas, 8 CF, 69 criterios, NB00–28, VIS01–18`; `.venv\Scripts\python.exe -B -m unittest discover -s tests` → `Ran 132 tests`, OK.
- **Criterios de 05 cubiertos:** G0.
- **Limitación:** no hay índice CodeGraph de este repo; el enunciado no está versionado; G2/G3 requieren a Alex.
- **Siguiente acción:** CF-02.1.

### CF-02.1 — Diagnóstico de demos y reproducción (Done)
- **Estado:** Done (R01, R05). 2026-12-08.
- **Causa demostrada (195055):** `diagnostic.stage=task_specification_decode`, `error_type=ValueError`, `http_status=200`, 1 llamada, 533 tokens. En `src/m01.py:336–368` ese stage solo lanza `ValueError("Invalid task specification")` cuando el JSON **sí** parsea pero incumple el contrato de 4 claves/tipos; un JSON inválido produciría `JSONDecodeError`. Reproducido sin red con `unknowns` como string → diagnóstico idéntico. Causa: respuesta del proveedor sintácticamente JSON pero fuera de esquema.
- **Causa demostrada (194638):** `NEEDS_CLARIFICATION` legítimo con TaskSpec y `clarification_questions`; `constraints` nulos porque el CLI envía `career/months/skills/data_constraints` vacíos y no propaga `budget/hardware/data_access`. La traza disponible (`resultados/trace-demo-01.jsonl`, 8 eventos) corresponde a esta demo; `trace_CLI` del segundo run la sobreescribió, pérdida registrada sin reconstruir raw.
- **Cambios mínimos:** traza nombrada por `run_id` (no por `request_id`), saneada a nombre de archivo seguro y escrita de forma atómica (`src/pipeline.py`).
- **Comando de prueba:** `.venv\Scripts\python.exe -B -m unittest tests.test_cf02_diagnostics -v` → 2 OK; suite completa `Ran 134 tests`, OK.
- **Criterios cubiertos:** R01 (causa demostrable y diagnóstico redactado), R05 parcial (error distinguible y mock de transporte; el resto de R05 se cubre con los tests de 429/TLS/200 inválido ya existentes y los de CF-03.5).
- **Limitación:** no se conservó la respuesta raw del proveedor; no se afirma el texto exacto, solo el tipo de fallo y su etapa.
- **Siguiente acción:** CF-02.2.

### CF-02.2 — Request estructurado y TaskSpec estricto (Done)
- **Estado:** Done (R02, R03, R04, R06). 2026-12-08.
- **Cambios:** `src/request_adapter.py` construye y valida el request compartido (UUID por intento, `months` entero positivo, `budget` finito ≥ 0 con 0 distinto de null, listas acotadas, `career/hardware/data_access` texto o null); `src/m01.parse_task_spec` exige un único objeto, rechaza claves duplicadas, `NaN`/`Infinity`, objetos múltiples o prosa, claves extra y tipos/longitudes fuera de contrato; el TaskSpecifier envía `response_format` `json_schema` a través de CAMEL y del mismo guard de presupuesto; `main.py` expone los campos estructurados y rechaza entrada inválida con código 2 sin construir cliente.
- **Comando de prueba:** `tests.test_cf02_request` → 11 OK; suite completa `Ran 145 tests`, OK. Smoke CLI real sin clave: `PARTIAL`, `llm_calls=0`, 5 documentos, traza `trace_CLI_CF022.jsonl`.
- **Criterios cubiertos:** R02 (`task.constraints` exactos, 0 conservado), R03 (omitidos → null/[], inválido sin red), R04 (válido aceptado; duplicados, no finitos, objetos múltiples y tipos incorrectos rechazados), R06 (aclaración → `NEEDS_CLARIFICATION` con 0 sesiones).
- **Context7:** consulta única sobre el endpoint OpenAI-compatible de Gemini; la documentación primaria confirma `response_format` y el parseo estructurado. `strict` no está confirmado para este endpoint → no se envía en el TaskSpec; la validación local estricta es la autoridad. El camino de auditoría conserva `strict: True` preexistente: riesgo a comprobar en la corrida viva G2.
- **Limitación:** la salida estructurada se verificó con transporte mock, no en vivo (sin autorización de cuota).
- **Siguiente acción:** CF-02.3.

### CF-02.3 — Cierre, validación y reporte consistente (Done)
- **Estado:** Done (R07; R08 modular). 2026-12-08.
- **Defecto confirmado (S05):** el informe se generaba antes del control K y, al degradar SUCCESS→PARTIAL, conservaba `Estado: SUCCESS`; el *fallback* por regex del snapshot podía declarar `valid=True` si la verificación principal fallaba.
- **Cambios:** `_verify_final_report_integrity` distingue `PASS`, `unauthorized_reference` e `integrity_unavailable` y nunca aprueba sin verificación; una sola decisión final degrada SUCCESS y fija `close_reason`; el informe se re-renderiza con estado, limitaciones y dictamen finales y se vuelve a verificar; si el documento definitivo tampoco pasa, se publica un informe mínimo sin propuesta ni citas. `control.final` registra `integrity_status` y `published_minimal_report`; `run.end` coincide con el estado final.
- **Comando de prueba:** `tests.test_pipeline` → 14 OK; suite completa `Ran 147 tests`, OK.
- **Criterios cubiertos:** R07 (cita ajena, excepción de K, crítico determinista ya cubierto por `test_llm_review_cannot_override_deterministic_critical_findings`, consistencia JSON/MD/traza). R08 modular 147 OK; R08 monolítico se revalida en CF-03.7/CF-06.
- **Limitación:** la suite monolítica no se re-ejecutó porque la distribución aún no se regenera desde este HEAD (CF-03.7).
- **Siguiente acción:** CF-03.1.

### CF-03.1 — Adaptador compartido y resultados por ejecución (Done)
- **Estado:** Done (R09, R11). 2026-12-08.
- **Cambios:** `src/run_service.execute_request` es la única frontera GUI/CLI: construye `run_id` seguro, resuelve la raíz desde el paquete (no CWD), crea `results/runs/<id>/`, ejecuta `run_pipeline` una vez y persiste `run.json`, `report.md` y la traza con escritura temporal + replace. `main.py` lo usa; `.gitignore` excluye `results/runs/*/`.
- **Separación motor/guardado:** `storage = {ok, run_dir, artifacts, errors}`; un fallo de directorio o de escritura no altera el estado del motor ni inventa persistencia, y `trace_missing` se reporta como error.
- **Comando de prueba:** `tests.test_cf03_run_service` → 7 OK; suite completa `Ran 154 tests`, OK. Smoke CLI real sin clave → `storage.ok=True` con `run.json`, `report.md` y traza en `results/runs/CF031_SMOKE/`.
- **Criterios cubiertos:** R09 (misma construcción y pipeline; paridad semántica entre dos corridas), R11 (IDs y directorios únicos, ID malicioso rechazado, colisión sin sobrescritura, fallo de escritura distinguido, UTF-8 y JSON serializable).
- **Limitación:** la GUI reutilizará `execute_request` en CF-04; la prueba de paridad GUI/CLI se añade allí.
- **Siguiente acción:** CF-03.2.

### CF-03.2 — DataEngine y transferencia efectiva al diálogo (Done)
- **Estado:** Done (R10, R15). 2026-12-08.
- **A05 resuelto:** el motor creado por `_get_engine` se propaga ahora a las sesiones S1 y S2 (`config.data_engine`), por lo que el despacho opcional de herramientas usa el mismo DataEngine por defecto, sin inyección manual.
- **A06 resuelto:** `run_pipeline` carga `lines_path` (`data/research_lines.csv`, 9 entradas preliminares) y lo pasa a `build_evidence`; el EvidencePack incluye `research_lines` reales; si no se cargan, se declara en limitaciones y no se inventan.
- **A07 resuelto:** `src/grounding_agent.py` implementa un `ConversableAgent` de AutoGen 0.2 real (`llm_config=False`, `human_input_mode="NEVER"`, `code_execution_config=False`) cuyo reply determinista invoca la misma `grounding_hints`; el proxy envía por el canal real y recibe las hints. `roles.snapshot()` muestra `backend=autogen` solo cuando el canal se usó; si falla, se registra `local_fallback` y una limitación.
- **Comando de prueba:** `tests.test_cf03_grounding` → 4 OK; `tests.test_data_engine` → 13 OK; `tests.test_pipeline` → 17 OK; suite completa `Ran 160 tests`, OK.
- **Criterios cubiertos:** R10 (hash congelado y paridad de IDs/scores entre dos instancias para consultas dev, vacía y OOV), R15 (el EvidencePack real llega al payload del coordinador, del analista y del auditor por transporte AutoGen/CAMEL simulado; `run_id` y `corpus_version` trazables; hints preventivas con GR001).
- **Limitación:** el uso efectivo de herramientas por el analista sigue siendo opcional y no se fuerza; se prueba en CF-03.3.
- **Siguiente acción:** CF-03.3.

### CF-03.3 — Herramientas, líneas y efecto de los controles (Done)
- **Estado:** Done (R16, R17, R18). 2026-12-08.
- **R16:** `dispatch_authorized_tool` valida tipo de herramienta, query acotada (≤500), `k` entero 1–5 sin coerción (`True` o `"3"` → `invalid_k`), `document_id` acotado, tamaño de respuesta y allowlist; un mensaje con dos `tool_request` no ejecuta nada. Prueba con transporte real y sin `data_engine` inyectado: el analista pide `topic_stats`, el resultado es el del motor real de la corrida y viaja al coordinador en `tool_results`; la traza registra `tool.dispatch`. Rutas de corpus/reglas/líneas se resuelven desde el paquete aunque cambie el CWD.
- **R17:** `src/research_lines.py` es el único loader validado (7 columnas, 9 líneas, IDs únicos con prefijo `L`, `status=preliminary`, URL http(s), fecha ISO); el pipeline lo usa y registra el motivo si falla; las líneas viajan como contexto preliminar separado y un `line_id` no es citable (`REF_UNKNOWN`).
- **R18:** contraste determinista con evidencia real: fixture válido → PASS; un solo ID ajeno → `REF_UNKNOWN` CRITICAL y estado distinto de PASS; sin documentos → no PASS. La auditoría no puede borrar críticos (`test_llm_review_cannot_override...`) y el protocolo CAMEL cubre cierre prematuro/rol/repetido (`test_m01_session`).
- **Comando de prueba:** `tests.test_cf03_integration` → 11 OK; suite completa `Ran 171 tests`, OK.
- **Limitación:** la invocación de herramienta es opcional; en vivo puede no pedirse y no se fuerza (se reportará «no invocada»).
- **Siguiente acción:** CF-03.4.

### CF-03.4 — Preflight, consentimiento y ledger único (Done)
- **Estado:** Done (O01, O02, O03). 2026-12-08.
- **Preflight:** `src.operation.SessionConfig` exige modelo ratificado, confirmación Free Tier y consentimiento; no pide RPM/TPM/margen ni autorización numérica. `evaluate_admission` aplica `L = 36 - intentos_24h` y admite el run con `min(18, L)` mientras `L >= 3`; bloquea con `local_budget_exhausted` si no alcanza y conserva el modo local. La configuración no sensible persiste entre reinicios; la clave es opcional vía DPAPI o queda solo en memoria.
- **Ledger:** `src/operation.Ledger` JSON versionado con escritura atómica + fsync, lock de escritura y lock de ejecución viva del SO (GUI/CLI comparten `%LOCALAPPDATA%\\ThesisAgentAI`), tope 18/run y 36/24 h, reserva **antes** del transporte y finalización después. Un intento pendiente cuenta como consumo incierto; ledger corrupto, reloj retrocedido o lock ocupado fallan cerrado sin reset. No guarda clave, consulta ni payload (solo tamaño).
- **Integración:** `_Budget` registra cada intento cuando recibe el ledger; `run_service.execute_request` exige `SessionConfig` para cliente vivo, reevalúa dentro del lock y no crea directorio ni hace HTTP si se bloquea. La CLI es local por defecto y solo habilita vivo con `--live` + preflight explícito; una clave en el entorno sin `--live` produce aviso y modo local.
- **Comando de prueba:** `tests.test_cf03_operation` → 15 OK; suite completa `Ran 186 tests`, OK. Canario sintético: ausente de `run.json`, `report.md`, traza, resultado y ledger; diagnóstico solo con tipo/estado HTTP.
- **Criterios cubiertos:** O01, O02, O03.
- **Limitación:** el preflight real contra AI Studio y la cuota efectiva requieren a Alex; aquí se verifican con reloj/transporte simulados. La ruta del ledger no se versiona.
- **Siguiente acción:** CF-03.5.

### CF-03.5 — Transporte y telemetría bounded (Done)
- **Estado:** Done (R12, R13, O04, O05, O06, O07, O09). 2026-12-08.
- **Retry único:** `_Budget._request_with_backoff` es la única puerta. Timeout y 503 reintentan con backoff (5, 10) y máximo 2 por run; 429 **solo** reintenta con `Retry-After` fiable (≥5 s, dentro del deadline), máximo 1; 401/403/400/404, TLS, DNS, formato inválido, payload o admisión no reintentan ni envían. `max_retries=0` del SDK se mantiene.
- **Telemetría:** por intento se registra fase, índices lógico/transporte, duración, timestamp, HTTP, clase de error, `finish_reason`, bytes de cuerpo y uso del SDK; el resumen añade `provider_attempts`, `logical_requests`, `retry_attempts`, `api_errors`, `output_errors`, `attempts_without_usage`, `usage_report`, tokens de entrada/salida/total conocidos y `wall_overrun_s`. `retries` deja de derivarse de `len(attempts) − llm_calls`.
- **Guardas de volumen:** consulta ≤16 KiB UTF-8, cuerpo serializado ≤64 KiB por intento y proxy de bytes en 60 s ≤ `floor(0.8·TPM)`; si no cabe o la espera supera el deadline, se cierra sin HTTP ni truncamiento silencioso.
- **Allowlist y cadencia:** host fijo al endpoint ratificado (ignora `LLM_BASE_URL`), modelo ratificado obligatorio antes de crear presupuesto, y limitador de sesión `min(12, RPM)` con separación `max(5, 60/RPM)` sembrado con los intentos recientes del ledger (incluye reinicios).
- **Comando de prueba:** `tests.test_cf03_transport` → 12 OK; suite completa `Ran 198 tests`, OK.
- **Limitación:** el ledger guarda estado técnico del intento, no el desglose de tokens (sí en `RunResult.attempts`); el uso real y la cuota siguen siendo del proveedor.
- **Siguiente acción:** CF-03.6.

### CF-03.6 — Modo local y contingencia sin API (Done)
- **Estado:** Done (O08, O12). 2026-12-08.
- **Modo local:** `src/local_explore.explore` reutiliza el mismo `DataEngine` y `build_evidence` (sin segundo algoritmo), no crea cliente, TaskSpec, propuesta ni dictamen; devuelve documentos Top-5 con ID/título/año/URL/score/resumen, estadísticas, líneas preliminares y limitaciones. Consulta vacía/OOV honesta y ≤16 KiB. `export_markdown` produce «Antecedentes documentales (sin IA generativa)», etiquetado como no-propuesta.
- **Persistencia y CLI:** `run_service.execute_local` guarda `exploration.json` y `antecedentes.md` en un directorio único; la CLI usa esta ruta por defecto. La prueba parchea `openai.OpenAI` y `httpx.Client` para fallar y la exploración sigue funcionando (sin red).
- **O12:** un modelo candidato (`gemini-3.5-flash-lite`) se rechaza antes de cualquier HTTP; `config/project.json` y el hash del corpus permanecen en la identidad ratificada. Política registrada: una migración exige decisión de Alex, rama de release nueva, suite offline, prueba viva autorizada y resultados separados; no hay fallback automático.
- **Comando de prueba:** `tests.test_cf03_local` → 8 OK; suite completa `Ran 206 tests`, OK.
- **Limitación:** la contingencia con evidencia real grabada depende de una corrida G2 previa; hoy G2 está pendiente.
- **Siguiente acción:** CF-03.7.

### CF-03.7 — Regresión agrupada y exportación monolítica (Done)
- **Estado:** Done (R14, R08). 2026-12-08.
- **Generador único:** `scripts/build_monolith.py` (SHA-256 `6ef560b6…`) fusiona `src/*.py` en orden de import, elimina imports del proyecto, emite los renombres necesarios y **anexa el `main.py` modular ya sin imports de `src`**. No se edita el monolito a mano. `scripts/verify_monolith.py` (SHA-256 `25363080…`) regenera, copia `config/`, `data/`, `evaluation/`, crea los adaptadores `tests/compat` y ejecuta la suite de producto contra el artefacto.
- **Artefacto verificado** (commit `5959a41`): `main.py` de 8 686 líneas, 349 830 bytes, SHA-256 `8b346e4ef9405e181a54d55d4af2ef3b235e3e1d3db7456f57ecabfec0258b1f`; no importa `src`; la importación no crea cliente ni GUI.
- **Paridad:** hash de corpus idéntico; IDs y scores idénticos para «aprendizaje», «deserción estudiantil», consulta vacía y OOV; generación repetible byte a byte para el mismo commit.
- **Comandos y resultados reales:** modular `.venv\Scripts\python.exe -B -m unittest discover -s tests` → `Ran 211 tests`, OK. Monolito `python scripts\verify_monolith.py . results\dist --suite` → `178 ran, 0 failures, 0 errors, 1 skipped`, OK. La diferencia 211/178 se explica: la suite monolítica excluye `test_foundation`, `test_a01_gemini`, `test_analyze_i2`, `test_i2_corpus` y `test_v03_runner`, que prueban probe/EDA/scripts/V03 y no el runtime del artefacto; el skip es la aserción de raíz modular, inválida dentro del paquete.
- **Criterios cubiertos:** R14 (importación sin `src`, sin GUI/API, exportación repetible y paridad sobre el artefacto real) y R08 (suites modular y monolítica nuevas, con comandos y resultados).
- **Limitación:** el artefacto se verificó en `results/dist/` (ignorado); la distribución entregable se regenera en CF-06 desde el commit final.
- **Siguiente acción:** CF-04.1.

### CF-04.1–.4 — Interfaz gráfica Tkinter, sesión, estados y exportación (Done)
- **Estado:** Done (U01–U13, O10); G1 offline con revisión visual manual pendiente. 2026-12-08.
- **Ventana (U01, U03, U04):** `src/gui.py` sobre el servicio compartido; consulta libre multilínea con scroll, carrera/plazo/presupuesto/acceso a datos opcionales, «Sin definir»/«Por determinar» → null, habilidades y hardware desplegables, `0` conservado como presupuesto. `Iniciar_ThesisAgent.bat` usa `%~dp0`, detecta `.venv\Scripts\python.exe`, no pasa claves y muestra diagnóstico si falta el entorno. `python main.py --gui` abre la ventana; abrir no hace red ni exige clave. Tk 8.6 verificado con el intérprete 3.12.
- **Sesión y worker (U02, U05, O10):** diálogo con clave enmascarada (solo memoria, widget limpiado), modelo ratificado de solo lectura, Free Tier/consentimiento, RPM/TPM/margen/autorización y enlaces AI Studio (solo al clic). Worker en hilo con cola y `after`; botones deshabilitados durante la ejecución (sin doble clic ni doble HTTP); cierre con ejecución activa pregunta si esperar; actividad real al terminar, sin progreso inventado.
- **Estados (U06, U07, U08, U10):** TaskSpec y preguntas reales; «Complementar y reintentar» construye una **nueva** consulta con contexto y nuevo intento explícito; `selected` se muestra solo si existe; `validation=null` se rotula «no ejecutada»; FAILED/PARTIAL no se presentan como éxito; el estado del motor no se reinterpreta.
- **Evidencia y exportación (U09, U11, U12, U13):** tabla con ID/título/año/score (rotulado «no probabilidad»)/URL, estadísticas con denominadores, líneas preliminares separadas, enlaces http(s) solo por doble clic; exportación Markdown UTF-8 atómica con manejo de error; abrir carpeta de resultados; scroll y redimensionado de widgets estándar.
- **Comando de prueba:** `tests.test_cf04_gui` → 14 OK (incluye render sin proveedor de NEEDS_CLARIFICATION, SUCCESS, PARTIAL/FAILED y local); suite modular `Ran 225 tests`, OK. Monolito regenerado (commit `4ef58ee`): 8 480→9 480 líneas, SHA-256 `5b969c0517cadf96d1cfb931e96245454ecf385e29e736afe47ea12bb5de3ca9`, `192 ran, 0 failures, 0 errors, 1 skipped`.
- **Limitación:** la revisión visual manual (contraste, teclado, scroll real) no se ejecutó en esta sesión sin pantalla; queda para Alex antes de G2/G4. No se probó una ejecución viva desde la GUI.
- **Siguiente acción:** CF-05.1.

### CF-05.1–.8 — Notebook analítico CRISP-ML(Q) (Done; Colab remoto pendiente)
- **Estado:** Done local (N01–N18, O13); G3 local PASS, G3 Colab remoto PENDIENTE de Alex. 2026-12-08.
- **Artefacto:** `notebooks/ThesisAgent_Analitica_CRISP_MLQ.ipynb` (33 celdas, 26 de código, salidas reales), generado por `scripts/build_notebook.py`, ejecutado con `nbclient`; SHA-256 `5d93fa7eec01088f9ab16b058fc4e793d20552cb4cd0a9f7cae5d0c31fb0908f`.
- **Cobertura:** NB00–NB28 (29 bloques) y VIS01–VIS18 (18 grupos); fases CRISP-ML(Q) con preguntas, método, resultado, interpretación dinámica, límites y handoffs. El notebook importa el `DataEngine` real, `build_evidence`, `load_research_inventory`, `validate_proposal` y la ruta `run_pipeline(client=None)`; no importa GUI, no llama a Gemini y no usa holdout.
- **Contenido verificado con salidas reales:** corpus 119/14 campos/hash; 73 sin resumen (61,34 %); ranking determinista y OOV vacío; consulta editable; EvidencePack y líneas preliminares separadas; Precision@5 DEV 0,20/0,80/0,80 (tres consultas I2, sin juicio independiente); contraste válido/ajena/sin evidencia; agregados públicos V03 por brazo; simulación de admisión R=20/23; paridad local/producto (IDs y scores idénticos, diferencia 0.0); riesgos; matriz NB/VIS calculada.
- **Bundle:** `results/dist/ThesisAgent_Colab.zip` (32 archivos, 628 411 bytes, SHA-256 `9b24f89277ea0533bd4908fa3905b30822d3b84d8a987d0e859b3e69f901c170`), con allowlist explícita, sin claves, `.venv`, `.git`, holdout, ledger ni resultados privados; validación de rutas/tamaño. `notebooks/GUIA_COLAB.md` y `requirements-analytic.txt` incluidos.
- **Comandos y resultados:** `scripts/build_notebook.py` → ejecución local sin errores; extracción del ZIP a un directorio temporal ajeno y ejecución completa → `0 errores`, 26 celdas de código, 15 figuras; `tests.test_cf05_notebook` → 8 OK; suite modular `Ran 233 tests`, OK.
- **Limitación:** no se ejecutó en Colab remoto (requiere a Alex); la revisión visual manual del notebook ejecutado no se realizó en esta sesión. No se afirma reproducción exacta en Colab hasta probarla.
- **Siguiente acción:** CF-06.1.

### CF-06.1–.2 — Paquete técnico, manifest y riesgos residuales (Done)
- **Estado:** Done (D01–D05, O14). 2026-12-08.
- **Paquete:** `C:\Users\alexa\Desktop\Ciclo 26-1\Analitica de Datos\PC4\delivery\v16\ThesisAgentAI` (52 archivos) con `main.py` monolítico de 9 480 líneas (SHA-256 `0658ec6194376f1bea5396fcc3a7df57ae00aa27a8df6ad6dac204a8b5c8ac77`, release `a32120a`), `Iniciar_ThesisAgent.bat`, `ejecutar_consulta.ps1` (clave enmascarada, sin argv), README del estudiante, `requirements.txt` directo + `requirements-lock.txt`, config/data/evaluation/evidencias, pruebas de producto y adaptadores.
- **Instalación limpia:** copia del paquete a un directorio temporal, `uv venv --python 3.12.16`, `uv pip install -r requirements.txt`, `uv pip check` → compatible, `import main` OK, `--version` 3.12.16. Smoke local desde CWD ajeno → artefactos en el paquete. Suite del paquete → `Ran 108 tests`, OK.
- **ZIP:** `ThesisAgentAI_v16.zip` SHA-256 `0655c91ee7e6332c457cbc5c24570e75bc7f87685910257a2713882a1be1199e` (232 439 bytes); soporte académico `Soporte_Academico_PC4_v16.zip` SHA-256 `0db445301594239b6f33df43dbb2f756932fd612d27af192ed24be5d09fc3d46`. Sin entradas duplicadas, absolutas, `..`, `.venv`, `.git`, holdout, ledger o caches.
- **Manifest:** `MANIFEST.json` enumera 52 archivos con bytes y SHA-256 verificados tras extraer, sin auto-hashearse; incluye snapshot/release, corpus, generador y límites. `integration_manifest.json` enlaza notebook/bundle, criterios R15–R18/N17–N18 y limitaciones.
- **Seguridad (D05):** escaneo por patrones de API keys/constantes asignadas → 0 coincidencias (no muestra contenido); canario sintético detectado en prueba; no se ejecutó auditoría de CVEs y no se declara libre de vulnerabilidades.
- **Riesgos (O14):** `evidencias/RIESGOS_OP.md` cubre OP01–OP22 con estado, control/evidencia y riesgo residual; no afirma riesgo cero.
- **Comando de prueba:** `tests.test_cf06_distribution` → 8 OK; suite modular `Ran 241 tests`, OK.
- **Limitación:** la verificación de G2/G3 remoto y la revisión visual siguen pendientes de Alex; el paquete es candidato, no una entrega aceptada.
- **Siguiente acción:** CF-07.1/CF-07.2 bloqueadas por Alex; CF-08.1 prepara el cierre candidato.

### CF-07.1 — G2: demo real GUI (Blocked por autorización)
- **Estado:** BLOCKED. 2026-12-08. Requiere que Alex autorice la corrida, verifique Free Tier/margen en AI Studio e introduzca su clave en la GUI.
- **No ejecutado:** ninguna llamada a Gemini; no se consumió cuota; no se inventó evidencia viva.
- **Runbook para Alex:** abrir `Iniciar_ThesisAgent.bat`, Configuración → confirmar Free Tier y consentimiento e introducir la clave (la app gestiona intentos internamente); usar una consulta pública (DEV01 es candidata, sin garantía de SUCCESS); registrar run ID, intentos, tokens conocidos/faltantes, latencia, estado, TaskSpec, propuesta y validación. Si no llega al diálogo, conservar el diagnóstico y no declarar G2.
- **Criterio de cierre:** TaskSpec válido, al menos una sesión real y propuesta sustantiva con validación, o bloqueo documentado con acción concreta.
- **Siguiente acción:** CF-07.2/CF-08.1 independientes.

### CF-07.2 — G3: Colab real (Pendiente de Alex)
- **Estado:** PENDING. Local PASS; Colab remoto no ejecutado.
- **Preparado:** `academic-support/ThesisAgent_Analitica_CRISP_MLQ.ipynb`, `GUIA_COLAB.md`, `ThesisAgent_Colab.zip` (SHA-256 `9b24f892…`), `requirements-analytic.txt`.
- **Acción de Alex:** subir notebook y bundle a Colab, runtime CPU, Ejecutar todo, registrar fecha/resultado/versiones y `PENDIENTE_COLAB` solo si falla. No requiere Gemini ni holdout.
- **Limitación:** la ejecución local y desde ZIP limpio no acredita Colab.

### CF-08.1 - G4: cierre sin falsas declaraciones (Done, aceptado con limitaciones)
- **Estado:** G4 ACEPTADO como prototipo académico verificable. 2026-12-08. No se declara aprobación de tesis ni envío al docente.
- **Paquete:** `PC4/delivery/v16/` con app ZIP, soporte académico, manifest, integration manifest, OP01–22 y guía. Hashes en CF-06.
- **Gates:** G0 PASS; G1 offline PASS; G2 favorable (PARTIAL/REVISE); G3 local PASS y Colab reconciliado; G4 ACEPTADO como prototipo con limitaciones explícitas.
- **Declaración:** el producto local, la distribución monolítica y el notebook analítico están implementados y verificados offline. G2 se ejecutó en v1.7 y v1.8 con resultado PARTIAL/REVISE (no SUCCESS); G3 Colab se conserva reconciliado sin re-ejecución. La revisión humana independiente y la auditoría de CVEs permanecen como límites. No se afirma aprobación de tesis, superioridad multiagente ni disponibilidad de cuota.
- **PR:** #32 `https://github.com/KiritoHyrules/thesisagent/pull/32` (abierto, no fusionado, 69 archivos).
- **Siguiente acción:** revisión de Alex, G2/G3 y decisión de release.

### Revisión senior PR #32 — remediación focalizada (8-dic-2026)
- **Histórico (sustituido por v1.6.1):** **GUI:** `SessionConfig.from_form`/`gui.build_session` adaptan los `Entry` de texto y el CLI al contrato entero estricto; `_apply_session` guarda la clave solo en memoria. Se eliminaron los valores históricos precargados (RPM/TPM/margen/autorización) y se exige declararlos. Pruebas: valores válidos, inválidos, margen desconocido, R=20 (16, rechaza), R=23 (admite), canario ausente del objeto de sesión.
- **Reintentos:** `_Budget` comparte `run_transport_retries`; máximo **1** reintento por petición lógica y **2** por ejecución entre TaskSpecifier/S1/S2/auditorías. Se conservan deadline, contabilización previa al transporte y ledger. Pruebas actualizadas y nueva prueba de tope compartido.
- **Ledger:** `load` valida esquema, tipos, IDs únicos, egress/status/usage, timestamp ISO, año, futuro y coherencia con `last_timestamp`; `count_since` ya no ignora entradas. Corrupción → `LedgerError` sin borrar ni reiniciar. Pruebas negativas en temporales.
- **Gemini:** se unificó `response_format` sin `strict` en TaskSpec y auditoría (la documentación primaria consultada no confirma `strict` en el endpoint compatible); la validación local estricta sigue siendo la autoridad. Pruebas ajustadas.
- **Integración analítica:** NB18/VIS17 ahora construye un TaskSpec de inspección explícito, el EvidencePack real y una tabla de 4 pruebas `offline_test` (R15 transporte/grounding, R16 herramientas, R18 control) con contrato de campos; NB26 muestra el manifiesto de integración y separa `offline_test`/`historical`/`live_authorized`. Se declara que no es diálogo vivo ni prueba causal de calidad. `scripts/build_integration_evidence.py` genera la evidencia ejecutando los tests; el bundle la incluye.
- **Regresión:** modular `Ran 250 tests` OK; monolito `200 ran, 0 failures, 0 errors, 1 skipped`; paquete limpio `Ran 109 tests` OK, `uv pip check` compatible; notebook local 0 errores y 16 figuras.
- **Hashes vigentes (paquete construido desde `845d213`):** monolito `51e137cb7619f21846ec00fa20190921ede5bd35502aedb0b6d9c213661fcb59` (10 882 líneas); app ZIP `07e0d7385455225edae89a75683d70b71b50663270f7a40d0fe000d6fefe9846` (252 183 bytes); soporte académico `1a34a8c34c928a6c803aeeaa4007043bdb5139c41405109f0ee2a3ffaa300e26` (1 056 150 bytes); notebook `de090bc2bea2955f0eccc300daefaefe9898e3cedba7458f1ae0171fec9ecf43`; bundle `13dfd6dae2d0119fc313ef1b0222ab918b1b19fc4ea13eb92dbdbd48d7fb6cb4` (607 228 bytes); `MANIFEST.json` con 58 archivos. Los hashes de los bloques CF-04/05/06 son históricos y quedan sustituidos por estos.

### Simplificación de configuración y admisión automática (v1.6.1, 8-dic-2026)
- **Configuración:** el diálogo pide solo clave, confirmación Free Tier y consentimiento; se eliminaron RPM, TPM, margen y autorización numérica de GUI, CLI y contrato. La configuración no sensible persiste entre reinicios (`%LOCALAPPDATA%/ThesisAgentAI/session.json`) y la clave se protege opcionalmente con DPAPI; sin DPAPI queda solo en memoria con aviso. Se puede eliminar la clave o toda la configuración.
- **Admisión:** sin autorización por sesión; `L = 36 - intentos_24h`, presupuesto `min(18, L)`, mínimo 3 para iniciar. Varias investigaciones consecutivas reutilizan la misma sesión; el ledger no se reinicia. Pacing fijo 12 inicios/min y 5 s; volumen 256 KiB/min.
- **UX:** estados y etapas con etiquetas amigables, actividad real desde el pipeline, reset de vista por ejecución, aviso de corpus (119 documentos, snapshot 2026-11-30, sin búsqueda en vivo) y exportación del resultado visible.
- **Pruebas:** `test_session_store`, dos corridas consecutivas, consulta con contexto opcional vacío, error→nueva corrida, agotamiento local, preservación de parciales, integridad del ledger, actividad real, exportación correcta y seguridad de la clave.
- **Regresión v1.6.1:** modular `Ran 271 tests` OK (1 skip DPAPI no aplicable); monolito `221 ran, 0 failures, 0 errors, 2 skipped`; paquete `Ran 110 tests` OK.

### Rediseño UI/UX v1.7 (8-dic-2026)
- **Sistema de diseño:** Tkinter/ttk con tema `clam` y módulos propios `src/ui_theme.py` y `src/ui_charts.py`; sin dependencias nuevas. Paleta académica, tipografía Segoe UI, tarjetas, badges, tiles de métricas y texto enriquecido.
- **Shell:** cabecera con marca/estado/configuración; barra lateral con consulta, contexto opcional plegado y colección; espacio de trabajo con acción primaria, etapas reales y pestañas Resumen/Propuesta/Evidencia/Validación/Lectura/Informe/Actividad. «Nueva» reinicia sin reconfigurar.
- **Analítica honesta:** el gráfico de barras y la cobertura se calculan desde el `EvidencePack` del run visible; se rotulan como similitud TF-IDF, no probabilidad ni calidad. Actividad usa eventos reales del pipeline; el fixture de resultado completo se declara como tal.
- **DPAPI real:** prueba de ida y vuelta ejecutada (no omitida) y reapertura persistida con clave protegida; `results/qa/ui/12_reapertura_persistida.png`.
- **Evidencia visual:** 14 capturas reales en `results/qa/ui/` (inicio, configuración, procesamiento, antecedentes local, gráfico, resultado, propuesta, validación, actividad, actividad real offline, parcial, error, segunda investigación y reapertura).
- **Regresión v1.7:** modular `Ran 276 tests` OK (1 skip); monolito `226 ran, 0 failures, 0 errors, 2 skipped`; paquete `Ran 110 tests` OK.
- **G3 reconciliado (sin re-ejecución):** notebook de090bc2… y bundle 13dfd6da… sin cambios; módulos analíticos byte-idénticos al repo (agents, data_engine, evaluation, grounding_agent, local_explore, m02_evidence, m03, request_adapter, research_lines, validation). Solo difieren m01/operation (transporte/admisión) y pipeline (observador de traza aditivo, diff de 6 líneas). La corrida Colab de 26 celdas, 16 figuras y 4/4 pruebas offline sigue aplicando; no se repitió.
### Cierre de defectos G2 v1.8 (8-dic-2026)
- **Run real preservado:** `b8a2418b803e42a4a619f9881d0d5d4e` (PARTIAL/REVISE) auditado y copiado sin modificar a `tests/fixtures/g2_run_v17/` como fixture etiquetado; no se repite ni se presenta como SUCCESS.
- **Restricciones:** `src/constraints.py` normaliza meses, presupuesto S/0, acceso a datos y hardware desde formulario, texto y alcance; registra fuentes y conflictos; `plan_within_months` ya no queda null.
- **Evidencia:** `EvidencePack.statistics.content` informa documentos con/sin resumen; validación determinista advierte `EVIDENCE_CONTENT_MISSING` y la UI/reporte condicionan la propuesta sin atribuir contenido no inspeccionado.
- **Grounding correctivo:** `_corrective_brief` transfiere a S2 código, severidad, mensaje y acción de cada hallazgo; la traza documenta los 0 hints sin forzar PASS.
- **UI:** resumen propuesta/viabilidad/riesgos/acciones; telemetría en Actividad; propuesta por secciones; alternativas; cronograma y referencias en tablas; informe Markdown legible; validación en español con separación determinista/semántica; PARTIAL con «Reintentar» explícito.
- **Evidencia visual:** 20 capturas en `results/qa/ui/` (seis del run real como fixture declarado).
- **Regresión v1.8:** modular `Ran 291 tests` OK (1 skip); monolito `241 ran, 0 failures, 0 errors, 2 skipped`; paquete `Ran 110 tests` OK (1 skip fixture).
- **Hashes v1.8-rc (histórico, sustituidos por el cierre definitivo):** monolito `07f5271c796201ef180428d3bf9beabcba69e8f59dfabdfa305eb907ecf42ca1` (11 756 líneas); app ZIP `fc8351bbc233ed8d8be349cca410aac020b413a0b4e1876e71a128c15c5d4cf4` (263 103 bytes); soporte académico `f0e5150b11668768be805b86e688b8b139e59260f0067018a6484ef251c9d226` (1 056 152 bytes); notebook y bundle sin cambios; `MANIFEST.json` con 59 archivos.
### G4 — Aceptación formal del prototipo académico (8-dic-2026)

- **Estado:** ACEPTADO como prototipo académico verificable e integrable; no es aprobación de tesis ni certificación científica.
- **Candidato:** código fuente final `4e55dc2`; monolito `4dff6e9dcba52c71d54e585d2ac1b3770210c55e7c754ec438a76681d830e876` (12 073 líneas); app ZIP `947a76c6635f2d24961962204f088a4d93d16a94f5c129569edcf1c32ea430c2` (266 682 B); manifiesto con 60 archivos.
- **Evidencia:** G2 v1.7 `b8a2418b…` (PARTIAL/REVISE); G2 v1.8 `a2b015b9…` (PARTIAL/REVISE, `call_limit`); G3 local y Colab reconciliados sin re-ejecución; 300/250/110 pruebas; 26 capturas reales.
- **Limitaciones explícitas:** ejecuciones vivas PARTIAL/REVISE; 0/5 documentos con resumen en los runs preservados; en `a2b015b9` la auditoría semántica final no existe y sus hallazgos iniciales quedan pendientes; el control K valida IDs, no contenido ni pertinencia; no hay evaluación humana V03 ni acceso a holdout; no se declara superioridad multiagente ni cuota garantizada.
- **Trazabilidad:** snapshot experimental `30a0c915c80aba1d8f6b3fb1b07655c5a4215e7b` (árbol `32770c29…`), código fuente final `4e55dc2` y distribución monolítica `4dff6e9d…` son identidades distintas. Las mejoras de admisión, UI y grounding v1.7/v1.8 no se atribuyen a los resultados experimentales históricos de V03.
- **Autorización:** Alex autorizó el cierre técnico, la formalización de G4 y la integración del PR #32. No se autoriza todavía un envío al docente; la entrega y sustentación quedan en su decisión.

### Cierre definitivo de aceptación v1.8 (run a2b015b9, 8-dic-2026)
- **Run real preservado:** `a2b015b9eb404e5f9d1236cae2a74165` (PARTIAL/REVISE, `call_limit`) copiado sin modificar a `tests/fixtures/g2_run_v18/`; no se repite ni se presenta como SUCCESS.
- **IDs:** `src/identifiers.py` separa `document_id` y `line_id`; `REF_UNKNOWN` queda reservado a documentos inexistentes, `LINE_ID_AS_REFERENCE`/`LINE_ID_UNKNOWN` explican las líneas; una propuesta sin documentos válidos sigue bloqueada. Control K verifica ambos espacios (`scope=document_and_research_line_ids`).
- **S2 pendiente:** `_semantic_pending_findings` conserva los hallazgos semánticos iniciales como `pending` y agrega `SEMANTIC_REVIEW_PENDING` cuando S2 no concluye o no hay auditoría final; el estado permanece REVISE/PARTIAL.
- **Evidencia:** 26 capturas en `results/qa/ui/` (incluye run v1.8 con validación pendiente).
- **Regresión:** modular `Ran 300 tests` OK (1 skip); monolito `250 ran, 0 failures, 0 errors, 2 skipped`; paquete `Ran 110 tests` OK (1 skip fixture).
- **Hashes definitivos (paquete desde `4e55dc2`):** monolito `4dff6e9dcba52c71d54e585d2ac1b3770210c55e7c754ec438a76681d830e876` (12 073 líneas); app ZIP `947a76c6635f2d24961962204f088a4d93d16a94f5c129569edcf1c32ea430c2` (266 682 bytes); soporte académico `9597dea98e5d28e6f722332d2e972fb115e0cfef9010ab3bc38977272bb74978` (1 056 151 bytes); notebook y bundle sin cambios; `MANIFEST.json` con 60 archivos.



## Verificaciones offline de aceptación (8-dic-2026)

- **GUI funcional:** `scripts/gui_smoke.py` ejecutó el flujo local real (formulario → worker → render → exportación) sin proveedor: `status=PARTIAL`, `local_retrieval`, 5 documentos, 0 llamadas, 0 sesiones, 5 filas de evidencia, informe etiquetado (3 536 bytes), `storage.ok=true`. Evidencia: `results/qa/gui_smoke.json`.
- **GUI visual:** se abrió la ventana real con Tk y se capturó a 1040×760. Se corrigió el layout detectado (el campo de consulta empujaba los botones fuera de vista y las filas de acceso/avanzadas se cortaban). Capturas locales `results/qa/gui_window*.png` inspeccionadas; no se versionan por incluir el escritorio. Texto legible, botones visibles, pestañas y scroll del campo presentes.
- **Notebook visual:** `scripts/audit_notebook_visuals.py` verificó **16 figuras** para **18 familias VIS** sin añadir figuras; solo `VIS02–VIS04` comparten una figura de 4 paneles. `missing_vis=[]`; auditoría en `results/qa/notebook_visual_audit.json` y hoja de contacto local. Se corrigió VIS10 (panel de líneas ilegible) a barra única + tabla de líneas; se preservaron las demás figuras.
- **Dependencias:** `pip-audit 2.10.1` sobre app/lock/analítico. Analítico: 0 hallazgos. App/lock: `pillow 10.4.0` (69 avisos, dependencia de CAMEL con `pillow<11`; el producto no carga imágenes/PDF) y `diskcache 5.6.3` (pickle de caché local, sin entrada remota ni caché de LLM). No se actualizaron dependencias; riesgo residual con límite en `results/qa/vulnerability_review.md`.
- **Manifiestos y ZIP:** paquete de 60 archivos, manifest sin auto-hash, hashes verificados tras extraer, sin entradas absolutas/`..`/`.venv`/`.git`/holdout/ledger/caches; escaneo de patrones sin coincidencias. Bundle Colab allowlisted con 34 archivos.
- **OP01–OP22:** matriz reconciliada en `evidencias/RIESGOS_OP.md`; OP15/OP17 siguen abiertos por Colab/demo viva; OP07/OP14 con controles locales; riesgo de dependencias registrado; no se declara riesgo cero.

## Instrucciones de aceptación G3 — Google Colab (Alex)

- **Notebook:** `C:\Users\alexa\Desktop\Ciclo 26-1\Analitica de Datos\PC4\thesisagent\notebooks\ThesisAgent_Analitica_CRISP_MLQ.ipynb` (SHA-256 `de090bc2…`).
- **Bundle:** `C:\Users\alexa\Desktop\Ciclo 26-1\Analitica de Datos\PC4\delivery\v16\academic-support\ThesisAgent_Colab.zip` (SHA-256 `13dfd6da…`).
- **Guía:** `C:\Users\alexa\Desktop\Ciclo 26-1\Analitica de Datos\PC4\delivery\v16\academic-support\GUIA_COLAB.md`.
- **Procedimiento:** abrir Colab → subir el `.ipynb` → Entorno de ejecución: CPU → ejecutar NB02; si no encuentra el repositorio, subir una vez el ZIP → Ejecutar todo. Sin API key, sin Gemini y sin holdout.
- **Consulta editable:** celda 17 (índice 16, primer comentario `# NB15 / VIS09`), línea `QUERY = ...`. Alternativa pública: `predicción de deserción estudiantil universitaria con datos públicos abiertos` (Top-1 esperado `D622b1aae890b9e98`, score ≈0,2429; 14 coincidencias de 119).
- **Resultados esperados:** 119 documentos, 73 sin resumen; 5 documentos en la consulta; VIS17 con 4/4 pruebas `offline_test`; 16 figuras; 0 errores; G2 pendiente declarado.
- **Evidencia a devolver:** fecha/URL de Colab, salida de NB03 (versiones), tabla de NB15 con la consulta alternativa, salida de VIS17/NB26 y confirmación de "Ejecutar todo" sin errores; descargar el `.ipynb` ejecutado o capturas. Si falla, devolver el error real y mantener G3 pendiente.

## Instrucciones de aceptación G2 — demo viva (Alex)

- **Launcher:** `C:\Users\alexa\Desktop\Ciclo 26-1\Analitica de Datos\PC4\delivery\v16\ThesisAgentAI\Iniciar_ThesisAgent.bat`.
- **Instalación única en el paquete (si `.venv` no existe):** desde esa carpeta, `uv venv --python 3.12.16 .venv`, `uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt`, `uv pip install --python .\.venv\Scripts\python.exe -r requirements-lock.txt`, `uv pip check --python .\.venv\Scripts\python.exe`. Luego doble clic al launcher o `& ".\.venv\Scripts\python.exe" main.py --gui`.
- **Consulta DEV01 (pública):** «Soy estudiante de Ingeniería de Sistemas con experiencia en Python y pandas. Quiero desarrollar una tesis en analítica de datos e IA aplicada a la predicción de deserción estudiantil universitaria usando datos públicos abiertos, con un plazo de 4 meses y presupuesto S/0.»
- **Campos:** carrera `Ingeniería de Sistemas`; habilidades `Python, pandas`; plazo `4`; presupuesto `0`; acceso `Solo fuentes públicas`; detalle `Datos públicos abiertos; dataset aún no identificado`; hardware vacío (no inventar GPU).
- **Configuración personal:** confirmar Free Tier sin facturación y consentimiento; introducir la clave en el campo enmascarado; copiar de AI Studio los RPM/TPM vigentes, el margen diario R y autorizar 18 intentos. No se asumen cuotas históricas.
- **Resultados:** `...\ThesisAgentAI\results\runs\<run_id>\run.json`, `report.md` y traza; exportación Markdown desde la GUI. No hay ping, list-models ni countTokens.
- **G2 válido:** TaskSpec válido sin preguntas bloqueantes, ≥1 sesión real y propuesta sustantiva con los 7 campos y validación registrada (SUCCESS/PASS o PARTIAL defendible con propuesta y validación). **Incompleto:** NEEDS_CLARIFICATION, 0 sesiones, `task_spec_missing`, sin `selected` o sin validación. No forzar SUCCESS.

## Decisiones y desviaciones

| ID | Fecha | Problema | Evidencia | Alternativas | Decisión y razón | Impacto en experimento/release | Aprobación si requerida |
|---|---|---|---|---|---|---|---|
| DEC-01 | PENDIENTE | — | — | — | — | — | — |

No repetir A03 ni editar decisiones históricas. Registrar cambios posteriores a V03; las decisiones de UX/Colab no modifican experimentos ya realizados.

## Diagnóstico de demos

| Demo | Status / close_reason | diagnostic y attempts | causa demostrada o desconocida | prueba regresión | corrección |
|---|---|---|---|---|---|
| 194638 | NEEDS_CLARIFICATION informado | PENDIENTE inspección local | PENDIENTE | PENDIENTE | PENDIENTE |
| 195055 | PARTIAL/task_spec_missing informado | PENDIENTE inspección local | PENDIENTE | PENDIENTE | PENDIENTE |

## Matriz de aceptación

Registrar resultados por ID de 05, con PASS / FAIL / BLOCKED / PENDING / N/A justificado (N/A solo si el criterio lo permite). Añadir filas necesarias, no marcar toda la matriz PASS con una sola suite.

| ID(s) | Estado | Comando/observación | versión | evidencia | limitación |
|---|---|---|---|---|---|
| R01–R08 | PASS offline | `test_cf02_*`, `test_pipeline`, `test_validation`, `test_m01_framework` | 3.12.16 | CF-02.1–.3 | G2 no ejecutado; R08 monolítico 192 OK |
| R09–R14 | PASS offline | `test_cf03_run_service`, `test_cf03_transport`, `test_cf03_export`, `verify_monolith` | 3.12.16 | CF-03.1/.5/.7 | Ruta viva no probada |
| R15–R18 | PASS offline | `test_cf03_grounding`, `test_cf03_integration`, notebook NB18/NB22 | 3.12.16 | CF-03.2/.3, CF-05 | Transferencia a proveedor real no probada |
| U01–U13 | PASS local | `test_cf04_gui`, `gui_smoke.py`, capturas visuales 1040×760; layout corregido | 3.12.16 | CF-04.1–.4 | G2 vivo pendiente |
| N01–N11, N13–N16 | PASS local | `test_cf05_notebook`; ejecución local y ZIP limpio; 16 figuras/18 VIS auditadas | 3.12.16 | CF-05.1–.8 | Layout HTML completo no renderizado |
| N17–N18 | PASS local | NB18/VIS17 con 4 pruebas `offline_test` (R15/R16/R18) y contrato de campos; NB26 manifiesto/modos; G2 pending | 3.12.16 | CF-05.4/.7, remediación | No es diálogo vivo |
| N12 | PENDING | Colab remoto no ejecutado | — | — | Alex ejecuta con GUIA_COLAB |
| D01–D05 | PASS | `test_cf06_distribution`; instalación limpia 110 OK (1 skip fixture); manifest 60 archivos; pip-audit con residual documentado | 3.12.16 | CF-06.1–.2 | Pillow/diskcache residual; sin actualizar |
| D06 | PASS | Ciclo de cierre con G4 aceptado como prototipo; limitaciones explícitas | - | CF-08.1 | Entrega/sustentación de Alex |
| O01–O10, O12–O14 | PASS offline | `test_cf03_operation`, `test_cf03_transport`, `test_cf03_local`, notebook NB21/NB23 | 3.12.16 | CF-03.4–.6, CF-05 | Preflight real y cuota los verifica Alex |
| O11 | BLOCKED | Sin autorización de corrida viva; 0 llamadas | — | CF-07.1 | Alex autoriza/clave |

## Evidencias del notebook y control de revisión v1.1

Si v1.0 ya se incorporó al repositorio, preservar sus evidencias y reconciliar solo criterios modificados. Registrar los impactos: CF-04 elimina la interpretación de un rol docente; CF-05 incorpora VIS01–18 y N13–N16; CF-06/07/08 verifican esas evidencias y la entrega académica separada. No invalidar pruebas previas de motor por este ajuste documental ni volver a ejecutar V03. Si ya existe un notebook, evaluar su brecha frente a 04 y completarla incrementalmente. No recrearlo por defecto.

| Evidencia | Estado | Ruta / observación |
|---|---|---|
| Matriz de VIS01–18 (incluye condicionados y motivos) | PENDIENTE | — |
| Interpretación por figura/panel y tablas; verificación de valores | PENDIENTE | — |
| Handoffs de las seis fases y QA transversal | PENDIENTE | — |
| Revisión visual real del notebook ejecutado y cambio de consulta | PENDIENTE | — |
| Distinción estudiante vs profesor del curso en UX/entrega | PENDIENTE | — |

## Gates finales

| Gate | Estado | Evidencia | Acción humana pendiente |
|---|---|---|---|
| G0 identidad | PASS con limitaciones | Inventario 08; `foco.py check` OK; corpus y `build_report` coinciden con HEAD; 132/132 tests | Ninguna |
| G1 offline | PASS con limitación | Modular 300/300 (1 skip DPAPI no aplicable); monolito 250/250; paquete 110/110 (1 skip fixture); GUI funcional+visual local; 0 HTTP en modo local | G2 vivo (Alex) |
| G2 demo real GUI | BLOCKED | Sin autorización/clave; 0 llamadas | Alex autoriza e introduce clave en GUI |
| G3 notebook local | PASS | Notebook ejecutado localmente (0 errores) y desde ZIP limpio; 16 figuras/18 VIS auditadas | Layout HTML completo no renderizado |
| G3 Colab remoto | PENDING | Notebook y bundle listos | Alex ejecuta con GUIA_COLAB y devuelve evidencia |
| G4 paquete | ACEPTADO (prototipo) | Paquete, ZIP, manifest, escaneo y riesgos; candidato 4e55dc2 | Entrega/sustentación de Alex; límites científicos explícitos |

## Rutas finales

- Launcher real: `PC4\delivery\v16\ThesisAgentAI\Iniciar_ThesisAgent.bat`
- main.py y directorio del producto: `PC4\delivery\v16\ThesisAgentAI\main.py` (12 073 líneas; SHA-256 `4dff6e9d…`, construido desde `4e55dc2`)
- Paquete técnico ZIP y hash: `PC4\delivery\v16\ThesisAgentAI_v16.zip` (SHA-256 `947a76c6…`, 266 682 bytes)
- Notebook .ipynb: `notebooks/ThesisAgent_Analitica_CRISP_MLQ.ipynb` (SHA-256 `de090bc2…`) y copia en `PC4\delivery\v16\academic-support\`
- Bundle Colab ZIP y hash: `ThesisAgent_Colab.zip` (SHA-256 `13dfd6da…`, 607 228 bytes)
- Guía Colab: `PC4\delivery\v16\academic-support\GUIA_COLAB.md`
- Informe de pruebas de release: `evidencias/integration_manifest.json`, `evidencias/build_report.json`, `evidencias/RIESGOS_OP.md`
- README: `PC4\delivery\v16\ThesisAgentAI\README.md`
- Manifiesto: `PC4\delivery\v16\ThesisAgentAI\MANIFEST.json` (60 archivos, sin auto-hash)

## Evidencia de V03 y pendientes científicos

Conservar agregados originales sin modificar. No hay juicios humanos V03 documentados en c20c443; si se dispone de otros autorizados, verificar procedencia y exposición real antes de incluir. No crear puntuaciones de consenso ni acceder a holdout. Verificación en segunda máquina y formalidades históricas E01/E04: registrar si se cumplen con evidencia real. Paper/presentación fuera de alcance.

**Declaración de cierre:** G4 ACEPTADO como prototipo académico verificable. El producto local (GUI/CLI), la distribución monolítica reproducible, la analítica y el notebook Colab están implementados y verificados offline (300 pruebas modulares, 250 monolíticas, 110 del paquete con 1 skip de fixture, notebook local y desde ZIP limpio, 26 capturas reales de la UI ejecutada). **No** se declara aprobación de tesis, superioridad multiagente, cuota garantizada ni envío al docente. Las ejecuciones vivas G2 son PARTIAL/REVISE: 0/5 documentos con resumen en los runs preservados y, en `a2b015b9`, S2 no concluyó y sus hallazgos semánticos quedan pendientes. G3 Colab se conserva reconciliado sin re-ejecución. Persisten la revisión humana independiente y la auditoría de CVEs como límites científicos.

## Control de revisión v1.2 e integración

Preservar evidencias existentes de 08 y estados reales. Registrar solo criterios nuevos o afectados. Referencia normativa 09. No alterar V03 ni declarar que correcciones posteriores fueron evaluadas en él.

| Evidencia | Estado | Ruta/observación |
|---|---|---|
| Motor normal llega a herramientas S1/S2 (R16), o corrección y regresión | PENDIENTE | — |
| Inventario de líneas preliminares y decisión documentada (R17) | PENDIENTE | — |
| Transferencia del EvidencePack a diálogo/auditor/validador e informe (R15) | PENDIENTE | — |
| Contraste determinista con evidencia/cita inválida (R18) | PENDIENTE | — |
| UI distingue recuperado/citado y muestra estadísticas reales (U13) | PENDIENTE | — |
| NB18/VIS17 y NB26 reproducen integración y distinguen modos (N17–18) | PENDIENTE | — |
| Manifiesto de integración con referencias a pruebas y versión release | PENDIENTE | — |

CF-05 adelantada solo permite cerrar el análisis histórico antes de CF-03; paridad e integración de release se comprueban después. Si un resultado vivo no está disponible, mantener G2 pendiente. Registrar causas y evidencia, no inventar salidas.

## Control de revisión v1.3: operación y riesgo (completar, no persistir credenciales)

Preservar 08 existente al importar por diff. Registrar políticas nuevas y su comprobación en CF-01/02/03/04/05/06/07/08, sin volver a iniciar tarjetas satisfechas. O01–O10/O12 offline; O11 vivo autorizado; O13 notebook; O14 release. Si alguna guarda propuesta impide flujo legítimo, registrar bytes/tiempo y causa, probar mejora mínima sin alterar restricciones/evidencia; no ampliar cap a ciegas.

| Evidencia de aceptación | Estado inicial | Resultado real / enlace seguro |
|---|---|---|
| Configuración única (Free Tier + consentimiento) confirmada por Alex, modelo, fecha y capacidad local disponibles; sin ID cuenta/clave | PENDIENTE | — |
| Ledger compartido GUI/CLI, persistencia, lock y guardas; pruebas con reloj/transporte | PENDIENTE | — |
| Retry y errores clasificados; telemetría sin secretos y faltantes diferenciados | PENDIENTE | — |
| Pruebas de ausencia de red en arranque, local, exportación y notebook | PENDIENTE | — |
| Demo viva G2: versión, run ID, intentos, tokens conocidos/faltantes, latencia, estado, dictamen | PENDIENTE | — |
| Si G2 falla: diagnóstico, nueva autorización o decisión de usar contingencia sin más llamadas | PENDIENTE | — |
| G3 y revisión interpretativa de recursos/risks O13 | PASS local / revisión visual pendiente | Notebook CF-05 | Alex revisa visualmente |
| Manual, manifiesto, riesgo residual O14 | PENDIENTE | — |

Matriz de riesgos operativa: usar OP01–OP22 de 10. Para cada fila registrar `ID | estado (ABIERTO / CONTROL PROBADO / PARCIAL / ACEPTADO CON LÍMITE) | control y versión | criterio O/R/U/N/D | evidencia redactada | riesgo residual | siguiente acción y responsable`. No declarar mitigado por especificación escrita; no convertir riesgos del proveedor en cerrados por mock. Enlazar riesgos históricos existentes sin sobrescribirlos. Registrar solo datos no sensibles de preflight necesarios para reproducibilidad; no almacenar dashboard/captura de cuenta o ledger real en Git/ZIP. El costo y la capacidad real del proveedor son desconocidos si no se observan. El uso local no sustituye al panel. El modelo alternativo no está probado.

## Revisión v1.4 (completar por excepción)

11 contiene hallazgos del snapshot y decisiones de diseño, no hechos nuevos del monolito. Por cada hallazgo aplicable registrar `presente / ya resuelto / no verificable` con función/versión, test o razón, acción mínima y IDs existentes de 05. Si un hallazgo se descartó por evidencia local, no implementar su solución sugerida. Registrar diferencia entre resultado del motor y estado de guardado, control K y veredicto final, compatibilidad Grounding AutoGen, tests de frontera, entorno Colab y paridad. No duplicar matriz ni logs en este registro. Si aparece un riesgo de seguridad explotable, registrar impacto, mitigación o bloqueo. Solo añadir evidencia nueva, conservar los registros previos del equipo.
