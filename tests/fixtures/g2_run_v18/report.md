# Informe ThesisAgent AI

- Estado: PARTIAL
- Llamadas LLM: 6
- Sesiones: 2
- Tokens reportados: 27829

## Tarea
- Interés: Predicción de deserción estudiantil universitaria mediante modelos de aprendizaje automático.
- Alcance: Desarrollo de un modelo predictivo utilizando bibliotecas de Python (pandas, scikit-learn) sobre conjuntos de datos públicos abiertos de instituciones educativas, limitado a un ciclo de vida de 4 meses sin costos operativos.
- Restricciones: meses=4, presupuesto=0, acceso=Solo fuentes públicas

## Evidencia
- Documentos recuperados: 5
- Con resumen inspeccionable: 0 de 5
- Versión corpus: ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba
- Aviso: ningún documento recuperado tiene resumen disponible; la propuesta se apoya en coincidencia léxica de título/palabras clave, no en contenido inspeccionado.

## Propuesta seleccionada

### Título
Predicción de deserción estudiantil mediante modelos de aprendizaje automático con datos abiertos

### Pregunta
¿Cómo optimizar la predicción de deserción estudiantil universitaria utilizando modelos de aprendizaje automático sobre datasets públicos?

### Objetivo
Desarrollar un modelo predictivo de deserción estudiantil utilizando Python y bibliotecas de código abierto, validando su desempeño con métricas de clasificación.

### Metodología
Metodología CRISP-ML(Q): 1. Comprensión del negocio y datos, 2. Preparación de datos (limpieza con pandas), 3. Modelado (scikit-learn), 4. Evaluación (F1-score, Recall), 5. Despliegue (reporte técnico).

### Datos requeridos
Datasets públicos de portales de transparencia universitaria o MINEDU (variables: edad, ciclo, rendimiento académico, procedencia).

### Métricas de evaluación
- F1-score
- Recall
- Precision y AUC-ROC para manejar el desbalance de clases típico en deserción.

### Cronograma
| Actividad | Inicio (sem) | Fin (sem) |
|---|---|---|
| Revisión bibliográfica y selección de datasets públicos | 1 | 2 |
| Limpieza, preprocesamiento y análisis exploratorio (EDA) | 3 | 5 |
| Entrenamiento y ajuste de hiperparámetros (XGBoost/RandomForest) | 6 | 10 |
| Evaluación de métricas e integración de explicabilidad (SHAP) | 11 | 13 |
| Redacción de tesis y conclusiones | 14 | 16 |

### Referencias del corpus (sin verificación científica)
| ID | Título | Autores | Año | Enlace | Contenido |
|---|---|---|---|---|---|
| D622b1aae890b9e98 | Diseño del proceso de validación de un modelo predictivo con metodología XGBoost para predicción de ingresos de personas naturales con información limitada en el sistema financiero | Miranda Vásquez, Isbella Merici | 2022 | https://alicia.concytec.gob.pe/vufind/Record/UUNI_ebc0a2ff1ea3622df5bd66cceee96c79 | no |
| D6f090b10a13b4946 | Validación de las técnicas de aprendizaje automático en el lenguaje de programación en R para mejorar los modelos de pronóstico de producción - Noroeste Peruano | Cuadros Durand, Misael José | 2025 | https://alicia.concytec.gob.pe/vufind/Record/UUNI_49f198bff6e49224b661a74e0f25a39e | no |
| L8e892736c917 | no encontrado en el EvidencePack | — | — | — | — |

### Alternativas
- Modelo predictivo de deserción basado en datos abiertos de MINEDU
  - Razón: Aprovecha la disponibilidad de datos públicos para aplicar técnicas de clasificación supervisada, alineándose con la línea de Inteligencia Artificial (L8e892736c917).
  - Supuestos: no declarados
  - Limitaciones: no declaradas
- Análisis comparativo de algoritmos de ML para deserción estudiantil
  - Razón: Enfocado en la validación de técnicas de aprendizaje automático, similar a los enfoques de optimización analítica encontrados en la evidencia.
  - Supuestos: no declarados
  - Limitaciones: no declaradas

### Supuestos y limitaciones de la propuesta
- Supuesto: Se asume que los datasets públicos contienen variables académicas y demográficas suficientes para el entrenamiento del modelo.
- Limitación: La propuesta constituye asistencia preliminar y requiere revisión y aprobación de un asesor humano
- Limitación: sin garantizar originalidad ni aprobación institucional. La calidad de los datos públicos puede requerir técnicas avanzadas de imputación.

## Validación
- Estado: REVISE
- Hallazgos: 2
- [WARNING] EVIDENCE_CONTENT_MISSING (evidence.documents): Ninguno de los 5 documentos recuperados tiene resumen disponible: la propuesta se apoya en coincidencia léxica de título/palabras clave, no en contenido inspeccionado.
  - Acción: Verificar el contenido de las fuentes antes de atribuir métodos o conclusiones; condicionar la propuesta y mantener REVISE/PARTIAL si no se confirma.
- [CRITICAL] REF_UNKNOWN (selected.reference_ids): Referencias inexistentes en EvidencePack.documents o con URL inválida: ['L8e892736c917'].
  - Acción: Reemplazar los IDs inválidos únicamente por document_id verificados de EvidencePack.documents.

## Limitaciones
- La sesión de diálogo no concluyó de forma válida (close_reason=call_limit); estado limitado a PARTIAL.
- Validación: REVISE
- Evidencia: 0 de 5 documentos recuperados tienen resumen; no se inspeccionó su contenido y las referencias no equivalen a verificación científica.