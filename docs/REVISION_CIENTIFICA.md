# Registro de decisiones científicas

Fuentes primarias: Wu et al., AutoGen, https://arxiv.org/abs/2308.08155v2; Li et al., CAMEL, https://arxiv.org/abs/2303.17760v2; Studer et al., CRISP-ML(Q), https://arxiv.org/abs/2003.05155v2 y https://doi.org/10.3390/make3020020. Citar originales con IEEE en paper; NotebookLM es interlocutor crítico, no autoridad ni fuente primaria. Verificar localización exacta antes de citar resultados.

| Decisión | Fundamento y límite |
|---|---|
| AutoGen como infraestructura; CAMEL como protocolo delimitado | Abstracciones conversacionales y role-playing; integración específica no evaluada por los papers. No requiere nested chat específico. |
| Roles separados | OptiGuide aporta precedente de comparación; no garantiza mejora ni aísla todas las variables de inferencia. |
| Grounding preventivo/correctivo | ALFWorld usa reglas al inicio y ante repetición; no equiparar con RAG. No hay evidencia textual suficiente de separación entre casos analizados para reglas y 134 tareas de evaluación. Tampoco se demuestra fuga. |
| Control sintáctico y límites | CAMEL permite mitigar/detectar anomalías; parser no garantiza cumplimiento semántico. Terminación local no prueba éxito global. |
| CRISP-ML(Q) adaptado | QA orientado a riesgo, requisitos medibles, evaluación independiente y reproducibilidad. No se presenta como estándar específico de LLM ni cumplimiento industrial. |
| Herramientas reales y datos verificables | Python calcula resultados; LLM no inventa cifras. Recuperación se evalúa aparte de generación. |

## Observaciones CRISP-ML(Q) y criterio de aceptación

Se incorporan criterios de éxito de negocio/ML/económicos, gates con riesgo residual, holdout, repetición acotada, comparación con autorrevisión, slices, contingencia y supervisión humana. Ver CONTROL_CALIDAD.md y tarjetas A02/A03/D04/V02/V03/E01. No se impone una infraestructura de monitoreo productivo. Dos matices: el corpus de búsqueda es común y debe congelarse; el holdout de consultas no es el corpus. La evaluación multietapa ayuda a reducir confusión por cómputo, pero no es una exigencia literal del paper de CRISP-ML(Q) ni garantiza igualdad de tokens. La temperatura cero no asegura reproducibilidad bit a bit. Estas son decisiones de ingeniería, pendientes de comprobación real y revisión documental puntual si el coordinador decide continuar el diálogo.
