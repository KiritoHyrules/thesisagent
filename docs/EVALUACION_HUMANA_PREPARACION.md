# Preparación de evaluación humana V03

Estado vigente: V03 live completado (16 checkpoints); evaluación humana pendiente. Incidente TLS y cambio de entorno documentados en results/i2/v03/README.md. Se generaron plantillas de 16 propuestas y 40 posiciones de recuperación por canal; no equivalen a juicios realizados. Los requisitos previos siguientes se conservan como procedimiento y no como ejecución pendiente. Alex coordina integración, freeze y auditoría final E04. Farid conserva la custodia local verificada y ya ejecutó V03 con alcance acordado antes del freeze; también consolida entregables y prepara la evaluación humana. I2 comprobó el original en hod/cases_holdout.csv: 8 075 bytes y SHA-256 coincidente con el de César, sin abrir consultas. Fecha: 1 diciembre 2026.

## Antes de evaluar

1. Confirmar SHA integrado, freeze.json y lote en modo live. Dry-run sirve para ensayar el flujo y no produce resultados finales.
2. César entregó el original a Alex y Farid recibió la copia en hod/cases_holdout.csv. I2 comprobó localmente tamaño (8 075 bytes) y SHA-256 exacto, sin abrir consultas. La ruta anterior thesisagent_private/cases_holdout.csv no es la ruta local vigente. Usar la ruta de hod al preparar los comandos; volver a comprobar el hash inmediatamente antes de ejecutar, tras confirmar el freeze. No editar el archivo ni crear sustitutos.
3. Obtener del lote el paquete neutral blind/blind_pack.md o .json y las plantillas generadas por scripts/run_v03.py. No usar la carpeta private ni blind_key_map.json para calificar. Mantener las consultas y salidas del holdout fuera del repositorio público; difundir solo agregados y ejemplos expresamente autorizados.
4. Registrar la identidad real de cada evaluador. Las etiquetas I2/I3 de los CSV son canales del runner, no acreditan que César participó. Si Alex ocupa el segundo canal, dejar constancia explícita de esa sustitución y de su participación como desarrollador/operador.
5. Si Farid ejecuta y prepara el lote, también tendrá exposición a consultas, trazas o asignación. No declarar su evaluación ciega por usar blind_id. Alex es desarrollador e integrador. Registrar la exposición de ambos; si no existe evaluador sin exposición, declarar evaluación interna no ciega. No fabricar consenso ni duplicar una puntuación para aparentar dos evaluadores.

## Decidir alcance antes de ejecutar

Confirmar por escrito con Alex el tiempo restante, saldo de cuota y plan ratificado del freeze. El plan completo previsto contiene ocho casos pareados; si se repiten dos casos hasta tres ejecuciones totales, son doce ejecuciones por brazo y veinticuatro en conjunto. Con tope de 18 llamadas por ejecución del brazo B, ese brazo puede consumir hasta 216 solicitudes; el total debe sumar el presupuesto real del baseline y los reintentos. La cadencia compartida y los 180 s por ejecución hacen necesario presupuestar el lote, no solo una consulta DEV01. No modificar repeticiones ni parámetros después del freeze para ajustarlos a posteriori.

Si el tiempo no permite el plan completo, aplicar únicamente la contingencia de A03/plan operativo confirmada y dejar su alcance en el freeze antes de ejecutar. El §7 del plan permite omitir repeticiones declarando variabilidad no estimada; por escasez de cuota prevé un mínimo de 5–6 pares, declarado exploratorio. Confirmar con Alex cuál queda congelado, sin seleccionar casos por sus resultados. Una corrida con los cuatro casos DEV conocidos es exploratoria, en otra carpeta y sección, y no sustituye V03. No renombrar DEV como holdout ni mezclar sus puntuaciones con el confirmatorio.

## Calificación individual

Usar evaluation/rubric.csv sin cambiar criterios tras ver el holdout. Puntuar cada criterio de 0 a 2 y justificar con el campo o pasaje observado:

- question_objective: alineación específica y verificable entre pregunta y objetivo.
- method_data: pertinencia metodológica y acceso realista a datos.
- method_evaluation: correspondencia entre método, métricas y protocolo.
- feasibility_schedule: plazo semanal, dependencias, habilidades y recursos.

En blind_ratings_I2.csv/I3.csv conservar blind_id y evaluator; rellenar los cuatro criterios y notes. No calificar según el nombre del sistema, estilo de redacción o expectativa de superioridad. Preservar rechazos y fallos: aplicar el tratamiento acordado en el protocolo, sin excluirlos selectivamente. No confundir ausencia de evidencia con un cero inventado en un campo no evaluable.

En relevance_I2.csv/I3.csv usar relevant_0_or_1 y reason; registrar evidencia consultada y la intención de la consulta. Una similitud positiva no demuestra pertinencia. Si no hay evidencia suficiente, dejar el juicio pendiente y documentarlo antes de consolidar. No usar las etiquetas DEV de PR29 como respuestas del holdout.

En grounding_I2.csv/I3.csv registrar supported_claims, evaluable_claims, na_no_abstract_claims y reason. Contar afirmaciones evaluables y respaldadas; referencias bibliográficas existentes no equivalen a afirmaciones sustentadas. Si no hay resumen o soporte disponible, aplicar N/A según contrato y registrar motivo; no rellenar 100 % por ausencia de afirmaciones evaluables.

## Desacuerdos y cierre

Guardar versiones individuales antes de comparar. Registrar por blind_id/criterio las dos puntuaciones, evidencia, decisión y responsable. Un acuerdo posterior no sustituye los juicios iniciales. Si no hay segundo evaluador disponible, declarar revisión individual, sin presentarla como consenso.

Alex conserva la clave de brazos y consolida mediante el subcomando score del runner ya revisado; revisar su ayuda antes de pasar rutas. Farid recibe agregados, métricas con denominadores, N/A, fallos por categoría y figuras para el paper. No ejecutar score/report sobre plantillas incompletas como si fueran resultados finales.

## Evidencia mínima que debe acompañar resultados

- SHA de código y corpus, freeze y execution_identity del lote; fecha, modelo y configuración efectiva.
- Número real de casos y repeticiones por categoría, éxitos/fallos, latencia, llamadas y tokens disponibles.
- Plantillas individuales privadas, exposición de evaluadores, desacuerdos y consenso solo cuando exista.
- scores.csv validado y agregados públicos sin revelar consultas custodiadas.
- Limitaciones por tamaño muestral, familiaridad del equipo con el sistema y disponibilidad de metadatos.

## Constancia de holdout disponible

Issue #9, comentario 7315591371 de César: custodia 2026-12-01T09:30:59-05:00; 8 casos (3 normal, 2 ambiguous, 2 restricted, 1 out_of_scope); SHA-256 1b98f3fc4b2e7994fe4c9a963abf7b7d30f8a8efe8fd91846d3aa496e23762ec. Farid confirmó recepción local en hod/cases_holdout.csv, tamaño de 8 075 bytes y hash exacto. Constancia reproducible en results/i2/holdout_custody_verified.json. En la verificación inicial no se abrieron consultas. Posteriormente el runner ejecutó el holdout original; las consultas y salidas completas permanecen privadas.
