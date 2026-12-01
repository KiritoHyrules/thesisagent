# Consolidación académica y preparación de evaluación

Estado al 1 diciembre 2026: BORRADOR REVISADO. Alex coordina integración/freeze y auditoría final E04; Farid prepara evaluación y ejecutará V03 tras integración/freeze y definición previa del alcance; el holdout original ya está recibido y verificado localmente. Se incorporaron tres corridas reales DEV01 reportadas por I1, separadas de V03 todavía no ejecutado en la evidencia disponible.

## Archivos

- `paper/ThesisAgent_consolidado_borrador.docx` y PDF: siete páginas (cubierta inglesa y seis de cuerpo) con plantilla aportada, autores/correos completos y estructura IMRyD. Arquitectura confirmada por Alex en revisión formal PR31. La extensión final 9–10 páginas sigue pendiente; se cerrará con resultados y discusión de V03, sin insertar páginas vacías.
- `presentation/ThesisAgent_consolidado_borrador.pptx` y PDF: trece diapositivas; PPTX editable con notas, figura real y tres corridas DEV01.
- `../docs/EVALUACION_HUMANA_PREPARACION.md`: procedimiento compatible con plantillas del runner, rúbrica, exposición de evaluadores, discrepancias y custodia.
- Builders: `scripts/build_consolidated_draft.py` y `scripts/build_consolidated_slides.mjs`, con runtime de autoría de Codex. El PDF de diapositivas se puede exportar desde el PPTX en LibreOffice/PowerPoint; esta revisión también generó una copia visual desde los PNG revisados.

## Verificación de artefactos

Word exportado y revisado a siete páginas; PDF abierto, texto extraíble y tres corridas comprobadas. Tablas ajustadas a columnas. Diapositivas renderizadas; figura del corpus revisada visualmente. PPTX: paquete y geometría sin hallazgos, trece diapositivas, Arial y reimportación con herramienta de autoría correctos. Estas comprobaciones validan artefactos, no resultados del experimento ni comportamiento nativo de PowerPoint.

## Evidencia que ya existe

- PR29 fusionado: 42d1055; PR30 fusionado: 85be799.
- D02 y D03 cerradas con conformidad formal de César registrada en issues #5/#6.
- PR28: e9dbfac, 119/119 offline; e5f2461 y 7cb042d combinados con main 85be799, 132/132 offline reproducidos por I2. Aprobación final 7cb042d publicada. Alex aceptó técnicamente DEV01 real: ambas auditorías válidas, PARTIAL/REVISE legítimo por disponibilidad de datos no confirmada. No es una propuesta aprobada.
- Relevancia DEV: preservar cinco desacuerdos I2/I3, no declarar consenso ni generalizar los tres casos.

## Pendientes para cerrar E02 y E03

1. Alex ya confirmó descripción técnica y tres DEV01 reales; faltan integración y SHA/freeze definitivo y trazas originales para auditoría independiente de métricas reportadas.
2. Farid recibió el original en `hod/cases_holdout.csv`: 8 075 bytes y SHA-256 coincidente con el de César, comprobados localmente. No se abrieron consultas ni se lanzó lote. Evidencia pública: `results/i2/holdout_custody_verified.json`.
3. Acordar alcance/contingencia antes del freeze; ejecución V03 por Farid después de integración y preflight. Calificar según exposición real del operador y del segundo revisor, sin declarar ceguera automática.
4. Incorporar métricas, fallos, denominadores, limitaciones y figuras reales. Conservar resultados técnicos separados de calidad experimental.
5. Enunciado original localizado y contrastado. Plantilla aportada por Farid es 2026 y enunciado nombra 2025: confirmar edición con Alex; completar extensión 9–10 con evidencia real, revisar y ensayar. Ver docs/REQUISITOS_DOCENTES_CONSOLIDACION.md: también requiere resolución la entrega en un único main.py y el contraste literal de clases AutoGen. No se cambia código de I1/I3 para resolverlo.

Esta entrega no cierra E01, E02, E03, V03 ni E04.
