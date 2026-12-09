# UI/UX redesign — ThesisAgent AI

Objetivo: transformar la app Tkinter/ttk en un producto académico con identidad visual, arquitectura de información y visualización analítica profesional, sin cambiar la arquitectura multiagente, corpus, holdout, V03 ni la lógica analítica. Rama `feat/final-product`; entrega en PR #32 (sin merge ni G4). Runner: `python -m unittest`.

## Specs

- **S1 (identidad y sistema).** Definir paleta, tipografía, espaciado, componentes, estados e iconografía coherentes; la UI no debe parecer formulario administrativo ni consola.
- **S2 (arquitectura de información).** Acción principal inequívoca («Analizar mi idea»), secundaria clara («Explorar antecedentes»), contexto opcional plegado, navegación comprensible y «Nueva investigación».
- **S3 (resultados estructurados).** Presentar resultados con tarjetas, métricas reales, tablas, secciones, referencias, validación, alertas/cronograma solo si hay datos, y detalle técnico bajo divulgación progresiva.
- **S4 (analítica visible).** Gráficos calculados desde el `RunResult`/`EvidencePack` reales; nunca métricas ficticias, confianza inventada ni datos de ejecuciones previas. Diferenciar similitud textual, pertinencia, cobertura y calidad.
- **S5 (corpus transparente).** Explicar alcance y procedencia (119 documentos, snapshot 2026-11-30, TF-IDF) sin fingir búsqueda en vivo.
- **S6 (progreso multiagente).** Eventos reales del pipeline con lenguaje claro; actividad técnica secundaria; sin simular agentes, tiempos ni porcentajes.
- **S7 (configuración y continuidad).** Mantener solo clave + Free Tier + consentimiento; persistencia y DPAPI reales; varias investigaciones y reapertura sin reconfigurar.
- **S8 (restricciones).** S/0; sin migración desproporcionada ni servicios pagos; toolkit evaluado y justificado; distribución reproducible y launcher intactos.
- **S9 (aceptación visual).** Ejecutar la UI real y capturar pantalla inicial, configuración, procesamiento, resultado completo, evidencia, validación, parcial, error/recuperación, segunda investigación y reapertura persistida. Comprobar legibilidad, contraste, redimensionado, sin recortes y accesibilidad básica.
- **S10 (reconciliación).** G3 ya ejecutado (26 celdas, 16 figuras, 4/4 pruebas); reconciliar identidad analítica y repetir solo lo afectado. G2 sigue pendiente. Reconstruir distribución, manifiestos y regresiones; publicar evidencia en PR #32.

## Tasks

- [x] T1. Feature doc y decisión de toolkit (`ui_theme.py`, `ui_charts.py`).
- [x] T2. Sistema de diseño: paleta, tipografía, botones, campos, tabs, tablas, badges, tarjetas, scroll.
- [x] T3. Shell: header, sidebar de consulta, workspace, estados vacío/en curso/error.
- [x] T4. Resultados: resumen con métricas y corpus, propuesta estructurada, antecedentes con gráfico real, validación, actividad real, informe.
- [x] T5. Configuración rediseñada, DPAPI real y continuidad entre investigaciones.
- [x] T6. Pruebas offline nuevas/actualizadas (estructura, gráfico real, estados, export).
- [x] T7. Verificación visual real con `scripts/ui_review.py` (capturas) e inspección.
- [x] T8. Rebuild monolito/distribución, regresiones, manifiestos/hashes, docs 03/05/08, push y comentario PR #32.

## Log

- L1 (solicitud, verbatim resumida): «Rediseño integral UI/UX… transformar ThesisAgent AI en un producto académico comprensible, visualmente profesional y funcional… investiga fuentes primarias… heurísticas de Nielsen… arquitectura de información… jerarquía visual, tipografía, espaciado y sistemas de diseño… visualización de datos y comunicación de incertidumbre… accesibilidad y prevención de errores… No copies interfaces… Auditoría de la experiencia actual… Rediseño visual y funcional… Integración analítica visible… Sistema multiagente… Configuración y continuidad… Restricciones de ingeniería… Criterios de aceptación visual… Reconciliación y cierre… La entrega esperada es una aplicación implementada y visualmente verificada».
- L2 (2026-12-08): push checkpoint `24d322b` y comentario de ingeniería en PR #32.
- L3: Toolkit elegido: **ttk/clam + sistema propio** (cero dependencias nuevas, offline, reproducible, control total). Descartado PySide6/Qt (~100+ MB, empaquetado y esfuerzo desproporcionados), wxPython (dependencia nativa pesada), web/Electron (rompe launcher y offline). `ttkbootstrap` evaluado como tema; se prefiere control propio para no añadir dependencia de terceros al ZIP reproducible.
- L4: Implementación del sistema de diseño, shell, resultados y gráficos; pendiente verificación visual.
- L5 (2026-12-08): implementado y verificado. `src/ui_theme.py` + `src/ui_charts.py` sin dependencias nuevas; shell con sidebar/workspace; pestañas Resumen/Propuesta/Evidencia/Validación/Lectura/Informe/Actividad; gráfico léxico y cobertura desde el run visible; DPAPI real; 14 capturas en `results/qa/ui/`; modular 276 OK, monolito 226 OK, paquete 110 OK; distribución desde `845d213` (app `07e0d738…`, académico `1a34a8c3…`, manifiesto 58). G3 reconciliado sin re-ejecución; G2/G4 pendientes.
