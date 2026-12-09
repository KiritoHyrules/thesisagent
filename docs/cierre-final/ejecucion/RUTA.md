# Ruta de ejecución selectiva — 8 tarjetas, subdivisiones internas

Leer solo la ficha activa con `foco.py show <ID>`; `part <ID> <n>` recupera texto literal y criterios. Alternativa manual: `indice.json` contiene los rangos, y las fichas están en CF-XX.md. No cargar JSON completo al contexto. El orden por defecto es el de 01; los bloqueos humanos se aparcan explícitamente. Las tarjetas y 08 gobiernan estados; esta lista es estática. `show` y las fichas CF incluyen una sugerencia MCP por microtarea; aplicar 13 solo si es útil. No cambia dependencias ni criterios. Los IDs de 05 pueden reaparecer en revisión final; no significan nuevas pruebas independientes.

| Microtarea | Objetivo | Criterios | Partes |
|---|---|---|---:|
| CF-01.1 | Inventario seguro y versión | G0 | 2 |
| CF-02.1 | Diagnóstico de demos y reproducción | R01, R05 | 1 |
| CF-02.2 | Request estructurado y TaskSpec estricto | R02, R03, R04, R06 | 1 |
| CF-02.3 | Cierre, validación y reporte consistente | R07, R08 | 1 |
| CF-03.1 | Adaptador compartido y resultados por ejecución | R09, R11 | 1 |
| CF-03.2 | DataEngine y transferencia efectiva al diálogo | R10, R15 | 2 |
| CF-03.3 | Herramientas, líneas y efecto de los controles | R16, R17, R18 | 2 |
| CF-03.4 | Preflight, consentimiento y ledger único | O01, O02, O03 | 2 |
| CF-03.5 | Transporte y telemetría bounded | R12, R13, O04, O05, O06, O07, O09 | 3 |
| CF-03.6 | Modo local y contingencia sin API | O08, O12 | 1 |
| CF-03.7 | Regresión agrupada y exportación monolítica | R14, R08 | 1 |
| CF-04.1 | Ventana mínima + lanzador + entrada | U01, U03, U04 | 1 |
| CF-04.2 | Configuración de sesión y worker | U02, U05, O10 | 2 |
| CF-04.3 | Aclaraciones y resultado por estado | U06, U07, U08, U10 | 1 |
| CF-04.4 | Evidencia, exportación y revisión manual | U09, U11, U12, U13 | 1 |
| CF-05.1 | Notebook real: entorno, bundle y arranque | N01, N02, N03 | 2 |
| CF-05.2 | Fases 1–2: EDA y preparación con interpretaciones | N04, N13, N14, N15 | 2 |
| CF-05.3 | Fase 3: TF-IDF, similitud y consulta editable | N05, N06, N07, N13, N14 | 2 |
| CF-05.4 | Seam analítico y controles ejecutables | N08, N17, N18 | 1 |
| CF-05.5 | Fase 4: evaluación de recuperación | N09, N13, N14 | 1 |
| CF-05.6 | Evaluación operativa histórica y consumo | N10, N13, N14, O13 | 2 |
| CF-05.7 | Fases 5–6, handoffs y calidad | N11, N13, N14, N15, N18, O13 | 2 |
| CF-05.8 | Run All local + revisión visual + preparación Colab | N01, N02, N07, N12, N13, N14, N15, N16, N17, N18, O13 | 2 |
| CF-06.1 | Paquete técnico reproducible y guía | D01, D02, D03, R14 | 1 |
| CF-06.2 | Allowlist, manifest y riesgos residuales | D04, D05, O14 | 2 |
| CF-07.1 | G2: única demo real autorizada | O11 | 2 |
| CF-07.2 | G3: Colab real (CPU, sin API) | N12, O13 | 1 |
| CF-08.1 | G4: cierre sin falsas declaraciones | D06, O14 | 1 |
