# Presentación consolidada tras V03

Fecha: 1 diciembre 2026. Versión vigente: PPTX editable y PDF de 16 diapositivas en este directorio, con notas para exponer. El antiguo deck de Spaces corresponde a un borrador anterior a V03.

Incluye ocho apartados docentes, corpus/EDA, arquitectura revisada, relevancia DEV, las tres corridas DEV01 y resultados automáticos del holdout: ocho pares AB sin repeticiones. Evidencias y denominadores en `results/i2/v03/`. El código congelado es 30a0c91; la decisión de alcance se registró antes del freeze.

Dos fallos TLS del baseline se conservan. El almacén de CA del entorno se alineó con Windows sin desactivar TLS ni cambiar código. Se reanudó el mismo lote/freeze; una corrida en curso sin checkpoint puede añadir consumo no conciliado. La presentación declara la desviación y no concluye superioridad multiagente.

Pendientes: evaluación humana individual, relevancia y grounding, consenso solo cuando exista, resultados humanos y ensayo final. No atribuir evaluaciones a César ni declarar ceguera no comprobada. Alex consolida el paper definitivo en LaTeX; el DOCX/PDF previo es fuente histórica de desarrollo.

Reproducción: `scripts/build_consolidated_slides.mjs` con Node y rutas del runtime de autoría y presentaciones; validación de paquete, geometría, fuentes y reimportación. El PDF se genera desde las 16 imágenes renderizadas. No ejecuta Gemini al construir el deck.
