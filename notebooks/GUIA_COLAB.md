# Guía de ejecución en Google Colab — PC4 Analítica

**Artefacto:** `ThesisAgent_Analitica_CRISP_MLQ.ipynb` + `ThesisAgent_Colab.zip`.
**Público:** profesor del curso de Analítica de Datos (evaluador de la PC4) y equipo que sustenta. No es un usuario de la aplicación.

## 1. Antes de abrir

- El recorrido obligatorio es **CPU, sin Gemini, sin clave de API, sin GPU y sin holdout**.
- El notebook usa únicamente el corpus congelado de 119 documentos y archivos públicos del repositorio.
- No se descargan fuentes en vivo ni se modifica el snapshot.
- Colab puede traer versiones distintas de Python/librerías. La celda NB03 muestra las versiones reales y registra desviaciones; el ranking se compara con tolerancia 1e-12.

## 2. Pasos

1. Abre [Google Colab](https://colab.research.google.com/) y sube `ThesisAgent_Analitica_CRISP_MLQ.ipynb`.
2. Entorno de ejecución → **Cambiar tipo de entorno → CPU**.
3. Ejecuta la primera celda de código (NB02). Si no encuentra el repositorio, pedirá subir **una vez** `ThesisAgent_Colab.zip`. El notebook valida rutas, tamaño y el SHA-256 del corpus antes de leer.
4. Si una importación analítica falla, instala solo lo indicado en NB03 con `requirements-analytic.txt` y **reinicia el runtime** antes de continuar. No instales AutoGen/CAMEL: no son necesarios.
5. Entorno de ejecución → **Ejecutar todo**. No requiere interacción posterior.
6. Registra fecha, resultado y versión de Colab por separado. Una ejecución local **no** equivale a una ejecución Colab.

## 3. Qué debe verse

- 29 bloques NB00–NB28 con títulos y celdas de código; 18 grupos VIS01–VIS18 con interpretación.
- Corpus: 119 registros, 14 campos, hash `ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba`.
- Ausencias: 73/119 sin resumen (se declara, no se imputa).
- Ranking determinista, consulta vacía/OOV sin coincidencias, consulta editable con cifras recalculadas.
- Precision@5 DEV de tres consultas (I2, no holdout) y advertencia de no generalización.
- Contraste determinista: cita ajena y ausencia de evidencia no producen PASS.
- Agregados públicos V03 por brazo, con límites explícitos.
- Paridad entre exploración local y ruta del producto sin cliente (mismos IDs y scores).
- Matriz de cobertura NB/VIS calculada por el propio notebook.

## 4. Límites

- No es una tesis completa, no aprueba propuestas y no sustituye revisión humana.
- No demuestra superioridad multiagente ni calidad académica de una propuesta.
- El holdout no se incluye ni se ejecuta; V03 no se repite.
- Si el runtime de Colab no permite ejecutar todo, conserva el error real y registra `PENDIENTE_COLAB`; no presentes una plantilla como ejecución.

## 5. Verificación local equivalente

Desde el repositorio:

```powershell
.\.venv\Scripts\python.exe scripts\build_notebook.py        # regenera y ejecuta localmente
.\.venv\Scripts\python.exe scripts\build_colab_bundle.py    # genera el ZIP
```

El ZIP se genera con allowlist explícita y sin claves, `.venv`, `.git`, holdout, ledger ni resultados privados.
