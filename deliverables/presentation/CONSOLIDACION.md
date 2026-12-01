# Presentación consolidada

Fecha: 1 diciembre 2026. Deck editable guardado en Spaces:

[ThesisAgent AI presentación consolidada pendiente de V03](page://page_ac60b19b41e48191b6534bc74227b178)

La versión publicada en los archivos de este directorio contiene trece diapositivas y notas: portada, problema y objetivos, marco teórico, metodología, materiales de datos, composición del corpus, arquitectura, recuperación y calidad, resultados técnicos y DEV, tres corridas DEV01, aceptación técnica con cierre parcial, V03 condicionado y conclusiones provisionales. El enlace de Spaces anterior conserva la primera versión; los archivos PPTX/PDF del PR son la revisión vigente para el equipo.

Copias para el equipo en este directorio: `ThesisAgent_consolidado_borrador.pptx` y `ThesisAgent_consolidado_borrador.pdf`. El PPTX se reconstruyó con el mismo contenido del deck de Spaces para incluirlo en GitHub sin depender del acceso a la cuenta personal. Reproducción: ejecutar `scripts/build_consolidated_slides.mjs` con Node y las rutas del runtime de Codex y la habilidad de presentaciones; requiere un destino PPTX nuevo. El paper se regenera con el Python de autoría y `scripts/build_consolidated_draft.py`.

El contenido I1/I3 se consolidó a partir del código y las evidencias revisadas; Alex confirmó en PR31 la descripción sustancial. Los tres DEV01 reales reportados se incorporaron con sus versiones y métricas, sin presentarlos como A/B o V03. Alex aceptó técnicamente el último: ambas auditorías válidas y PARTIAL/REVISE legítimo por disponibilidad de datos no confirmada.

Fuentes: PR28 e9dbfac (119/119 pruebas offline); PR30 83e53d3 (11/11 runner, 35/35 evaluación); PR29 y revisión de César 6139082852; data/source_manifest.json; results/i2/corpus_stats.json; evaluation/rubric.csv. Las cifras I2/I3 de relevancia utilizan distinta evidencia y no constituyen consenso.

Antes de finalizar: incorporar SHA y freeze, resultados V03 y evaluación humana; sustituir conclusiones provisionales por conclusiones respaldadas; comprobar duración docente y ensayar demo/contingencia etiquetada. DEV01 ya fue ejecutado: falta el experimento, no la ejecución del smoke.

Custodia actualizada: holdout original recibido en `hod/cases_holdout.csv`, 8 075 bytes y SHA-256 exacto verificados localmente. V03 no ejecutado; pendientes freeze y alcance. La alternativa DEV solo aplica como contingencia exploratoria por tiempo/cuota.
