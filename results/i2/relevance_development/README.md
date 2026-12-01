# Evidencia I2 — Relevancia de recuperación en desarrollo

Fecha de los juicios: 1 de diciembre de 2026. Evaluador: Farid (I2), mediante revisión humana asistida en chat. Vinculación: D04; insumo para I3, sin completar V01 ni V03.

## Resultado

| Consulta | Etiquetas finales por rango | Precision@5 |
|---|---|---:|
| aprendizaje automático detección anomalías | 1, 0, 0, 0, 0 | 0.20 |
| minería de datos predicción | 1, 1, 1, 1, 0 | 0.80 |
| software engineering testing | 1, 1, 0, 1, 1 | 0.80 |

Precision@5 = documentos pertinentes en los cinco primeros resultados / 5. Promedio de las tres consultas: 0.60 (9 pares pertinentes de 15). No es accuracy, recall ni una estimación de calidad del sistema completo. No se fijó un umbral de aprobación para esta revisión.

## Procedimiento y trazabilidad

Se revisaron las tres consultas de desarrollo ya presentes en results/i2/relevance_template.csv. El ranking se obtuvo del recuperador TF-IDF/coseno sobre título, resumen y palabras clave, sin ajustar el motor con estas etiquetas. El corpus utilizado tiene 119 documentos y SHA-256 ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba.

Criterio: 1 indica respaldo directo al tema y tarea consultados; 0 indica relación genérica o tarea diferente; una duda se mantiene pendiente hasta recibir evidencia y juicio humano. La ausencia de resumen no demuestra irrelevancia. Los 15 resultados revisados carecen de resumen en este corpus.

Farid juzgó primero títulos/palabras clave. Cinco pares quedaron dudosos. El asistente presentó descripciones de ALICIA y textos de autores, y Farid confirmó las etiquetas finales. Para la segunda consulta, aclaró después del ranking inicial que predicción incluye clasificación de categorías y pronóstico de valores futuros. Esta aclaración y los juicios iniciales se conservan. La primera consulta mantiene juicios basados en títulos; no se afirma revisión exhaustiva de los textos clasificados como 0.

Para el artículo sobre agentes se consultó la prepublicación v2, no la versión editorial indexada en el corpus. Las notas identifican esa diferencia. Los textos externos sirvieron para evaluar pertinencia; no se incorporaron al corpus.

## Archivos

- judgments_farid.json: 15 juicios finales, razones, metadatos y copia de cada juicio inicial.
- source_evidence.json: cinco notas de evidencia, enlaces y versiones consultadas. Son paráfrasis, no copias integrales ni verificaciones de disponibilidad futura.
- metrics.json: cálculo y comprobación de reproducción del ranking.
- i3_blank_template.json: metadatos y espacios vacíos para una revisión independiente.
- sha256_manifest.json: integridad de los archivos del paquete y del verificador; no constituye una congelación oficial del sistema.

## Reproducción

Desde la raíz del repositorio, con el entorno común activado:

```powershell
python -m scripts.verify_i2_relevance
```

El comando verifica el hash del corpus, los 15 IDs y su orden, metadatos y etiquetas; recalcula métricas y regenera la plantilla vacía y el manifiesto. No requiere LLM ni accede al holdout. Guardar cualquier evaluación rellenada de I3 con otro nombre antes de regenerar.

## Revisión independiente de I3

Entregar primero únicamente i3_blank_template.json y el criterio de pertinencia e intención de las tres consultas. Para minería de datos, la intención incluye clasificación y pronóstico; para anomalías, detección de anomalías; para software, pruebas de software. I3 debe consultar las fuentes necesarias y guardar etiquetas, motivos y fuentes en su propia copia antes de abrir judgments_farid.json, metrics.json, source_evidence.json o este informe de resultados. Si ya vio las etiquetas, declarar esa exposición; no llamarla revisión ciega.

Después comparar ambos conjuntos, registrar desacuerdos y su resolución sin sobrescribir los juicios individuales. No hay aún acuerdo entre evaluadores ni etiquetas de consenso. No usar estos casos como holdout.

## Interpretación y límites

La consulta sobre anomalías muestra recuperación de trabajos de predicción que no responden a la tarea específica según los títulos. Las otras consultas alcanzan 4/5 documentos pertinentes con evidencia ampliada. Esto sugiere una limitación de coincidencia léxica y especificidad temática en estos ejemplos; no demuestra su causa ni una mejora experimental. La selección de solo tres consultas, la aclaración posterior de intención y las distintas profundidades de evidencia limitan cualquier generalización. Faltan la evaluación independiente de I3 y el protocolo experimental final.

Estado: evidencia de desarrollo preparada para revisión de I3. Este paquete no cierra tarjetas ni sustituye la aprobación del revisor.
