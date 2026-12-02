# Estado de consolidación académica

Estado al 1 diciembre 2026: V03 real ejecutado, evaluación humana y cierre E04 pendientes. Alex coordina el paper definitivo en LaTeX y E04. Farid custodia el holdout, operó V03 y actualizó la presentación.

## Evidencia vigente

- Código congelado 30a0c915c80aba1d8f6b3fb1b07655c5a4215e7b, árbol 32770c29ad9795577362f176df48900f9b23adf3; 132/132 pruebas offline previas.
- Holdout original: 8 075 bytes, SHA-256 exacto antes y después de ejecutar; casos y checkpoints privados.
- Alcance registrado antes del freeze: ocho casos originales AB, 16 ejecuciones, sin repeticiones adicionales. Freeze y metadatos públicos en `results/i2/v03/`.
- Dos fallos TLS del baseline retenidos, ajuste del almacén CA local documentado y una ejecución B interrumpida antes de checkpoint; comparación con incidencia de entorno, sin inferencia de superioridad. Reanudación del mismo lote: tres checkpoints reutilizados y trece nuevos.
- Agregados automáticos disponibles, sin calificaciones humanas inventadas. El runner generó por canal 16 filas de rúbrica, 16 de grounding y 40 posiciones de relevancia.
- Presentación PPTX editable/PDF actualizada a 16 diapositivas, con notas e incidente explícito.

## Fuentes y entregables

`results/i2/v03/automatic_aggregate.json`, `freeze_public_metadata.json` y README sustentan los resultados para el artículo de Alex. `docs/EVALUACION_HUMANA_PREPARACION.md` describe juicios individuales y exposición real de evaluadores. Las tres corridas DEV01 están separadas del holdout en `results/i2/dev01_real_reported.json`.

El DOCX/PDF de 7 páginas de PR31/21963ed conserva el borrador de desarrollo anterior a V03; no es el paper final. Alex debe incorporar resultados y limitaciones en LaTeX, comprobar 9–10 páginas, año de plantilla 2025 frente al archivo 2026 recibido, y requisitos literales de código en main.py/clases de frameworks durante E04.

## Pendientes

Completar juicios humanos sin alterar las salidas, conservar desacuerdos y consenso cuando corresponda, declarar evaluación interna no ciega si Farid/Alex conocen la asignación, incorporar métricas humanas reales, ensayar presentación y demo, y cerrar E02/E03/E04 con revisión. No se declara el proyecto terminado por haber completado la ejecución automática.
