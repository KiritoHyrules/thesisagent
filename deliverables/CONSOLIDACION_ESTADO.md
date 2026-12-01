# Consolidación académica y preparación de evaluación

Estado al 1 diciembre 2026: BORRADOR. Alex coordina integración, DEV01, demo y V03; Farid consolida documentos y prepara evaluación. No hay resultados experimentales reales añadidos en esta entrega.

## Archivos

- `paper/ThesisAgent_consolidado_borrador.docx` y PDF: seis páginas provisionales. Integran datos I2, arquitectura revisada I1 y protocolo I3 desde código/evidencia. Los aportes personales I1/I3 en main seguían pendientes; requieren confirmación de Alex.
- `presentation/ThesisAgent_consolidado_borrador.pptx` y PDF: once diapositivas; PPTX editable con notas y figura real del corpus.
- `../docs/EVALUACION_HUMANA_PREPARACION.md`: procedimiento compatible con plantillas del runner, rúbrica, exposición de evaluadores, discrepancias y custodia.
- Builders: `scripts/build_consolidated_draft.py` y `scripts/build_consolidated_slides.mjs`, con runtime de autoría de Codex. El PDF de diapositivas se puede exportar desde el PPTX en LibreOffice/PowerPoint; esta revisión también generó una copia visual desde los PNG revisados.

## Verificación de artefactos

Word renderizado a seis páginas; PDF abierto y texto extraíble. Diapositivas renderizadas; figura del corpus revisada visualmente. PPTX: paquete y geometría sin hallazgos, once diapositivas, Arial y reimportación con herramienta de autoría correctos. Estas comprobaciones validan artefactos, no resultados del experimento ni comportamiento nativo de PowerPoint.

## Evidencia que ya existe

- PR29 fusionado: 42d1055; PR30 fusionado: 85be799.
- D02 y D03 cerradas con conformidad formal de César registrada en issues #5/#6.
- PR28 e9dbfac: revisión offline 119/119 pruebas OK; no equivale a aceptación con proveedor real.
- Relevancia DEV: preservar cinco desacuerdos I2/I3, no declarar consenso ni generalizar los tres casos.

## Pendientes para cerrar E02 y E03

1. Alex confirma descripción técnica y aporta DEV01 real, integración y SHA definitivo.
2. Confirmar acceso privado al holdout original y su hash. La constancia de César acredita custodia; no acceso de Alex.
3. Freeze y ejecución V03 por Alex; Farid recibe paquete humano y califica según exposición declarada.
4. Incorporar métricas, fallos, denominadores, limitaciones y figuras reales. Conservar resultados técnicos separados de calidad experimental.
5. Obtener enunciado y plantilla oficiales, comprobar extensión y formato, cerrar referencias y nombres de autores, revisar y ensayar. El borrador de seis páginas no acredita las 9–10 páginas previstas en el plan.

Esta entrega no cierra E01, E02, E03, V03 ni E04.
