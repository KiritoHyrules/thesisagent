# V03 ejecutado y métricas automáticas

Lote real del 1 de diciembre de 2026, bajo custodia de Farid. Alcance acordado antes del freeze: ocho casos originales, ambos brazos A/B, 16 ejecuciones y sin repeticiones adicionales por restricciones operativas. No se estima variabilidad entre repeticiones. Alex confirmó margen de cuota y uso exclusivo; el dato RPD 44/500 comunicado era máximo registrado en 28 días, no un saldo diario exacto.

Código congelado: `30a0c915c80aba1d8f6b3fb1b07655c5a4215e7b`; árbol `32770c29ad9795577362f176df48900f9b23adf3`. CPython 3.12 y 132/132 pruebas offline previas. Modelo `gemini-3.1-flash-lite`, 12 RPM y separación mínima de 5 s; dos pasadas nominales de baseline. Hash y denominadores en los JSON de este directorio. El holdout conserva sus 8 075 bytes y SHA-256 original tras el experimento.

## Resultados disponibles

| Estado operativo | A: baseline, n=8 | B: multiagente, n=8 |
|---|---:|---:|
| SUCCESS | 0 | 2 |
| PARTIAL | 3 | 2 |
| NEEDS_CLARIFICATION | 3 | 4 |
| FAILED | 2 | 0 |

| Métrica de checkpoints | A | B |
|---|---:|---:|
| Latencia media (s) | 8,482 | 17,127 |
| Latencia mediana (s) | 4,999 | 7,055 |
| Llamadas registradas | 9 | 27 |
| Tokens informados conocidos | 14 432 | 78 767 |
| Ejecuciones sin reporte de tokens | 2 | 0 |
| Errores API registrados | 2 | 0 |

Son 36 llamadas y 93 199 tokens conocidos en checkpoints completos, no una conciliación exacta del consumo del proveedor. Las latencias corresponden a las ejecuciones registradas, no al tiempo total del experimento.

## Incidente y límites de interpretación

El baseline registró dos APIConnectionError por certificados TLS antes de producir propuestas. Se interrumpió el proceso durante una ejecución de B aún sin checkpoint. Se diagnosticó CERTIFICATE_VERIFY_FAILED y se alineó únicamente el almacén de CA del entorno Python con certificados de Windows ya confiables para autenticación de servidor. TLS permaneció activo, no se modificó el software congelado y se conservaron backup y hashes del almacén local. El ajuste del entorno después del freeze es una desviación explícita.

Se reanudó el mismo lote y freeze: tres checkpoints reutilizados y trece nuevos, preservando los dos FAILED originales. La ejecución en curso interrumpida puede haber consumido llamadas/tokens adicionales no registrados; no se considera repetición planificada ni evidencia independiente. No se elimina ninguno de los 16 resultados. Los fallos de infraestructura asimétricos y el cambio de entorno impiden presentar esta comparación como confirmación limpia de superioridad. Cualquier nueva ejecución exige registrar su carácter de reevaluación sobre casos ya utilizados.

SUCCESS/PASS es estado del software, no aprobación humana de una tesis. Algunos checkpoints de B no informan validation.status: se conservan como NOT_REPORTED en el agregado, sin inventar un veredicto.

## Evaluación humana pendiente

El runner generó paquete neutral y plantillas de rúbrica, relevancia y grounding para ambos canales. No existen todavía juicios humanos V03, Precision@5 humana, consenso ni acuerdo entre evaluadores. Los canales I2/I3 no atribuyen participación a César: registrar Farid/Alex y su exposición real. Reportar evaluación interna no ciega si corresponde. Preservar puntuaciones individuales y desacuerdos antes de consensuar.

El informe automático se generó mediante los subcomandos originales `score` (sin CSV humanos) y `report`. Los JSON públicos se calcularon desde los 16 checkpoints completos con agrupación por brazo, conteos y sumas/medias/medianas; no se publican casos, consultas, claves, rutas privadas, propuestas ni checkpoints. El paper definitivo de Alex debe incorporar estas limitaciones junto a las métricas; el DOCX/PDF de desarrollo anterior sigue siendo un borrador histórico.
