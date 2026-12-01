# Correcciones de PR #18 y coordinación I2

Fecha: 2026-12-01. Cambios locales sobre `FaridBranch`, base `8c7e33c`.
Responde a la revisión de I1:
https://github.com/KiritoHyrules/thesisagent/pull/18#issuecomment-7300421969.

## Cambios

- Dependencias directas alineadas con A03: NumPy 1.26.4, pandas 2.3.3,
  SciPy 1.17.1, Pillow 10.4.0. Se mantienen scikit-learn 1.9.1,
  matplotlib 3.11.2 y BeautifulSoup 4.15.0.
- Lock I2 regenerado con 22 paquetes. ContourPy 1.3.3 evita el requisito
  NumPy >=2 de 1.4.0. El resolvedor seleccionó Narwhals 2.30.0 y añadió
  pytz requerido por pandas. El nombre typing-extensions se normalizó.
- El EDA escribe cabeceras explícitas para la plantilla de relevancia aunque
  no existan resultados; ya no indexa `review[0]` cuando está vacío.
- Una prueba nueva ejecuta el EDA completo con un corpus sintético sin
  coincidencias y comprueba cabeceras, cero filas, cuatro PNG y corpus intacto.
- No se modificaron DataEngine, el corpus, los documentos académicos ni módulos I1/I3.

## Validación real

- Entorno virtual nuevo, Windows, Python 3.12.10; I1 reportó 3.12.16.
- 73 paquetes instalados: versiones en `environment-common.lock.txt`.
- `pip check`: `No broken requirements found.`
- Importaciones de AutoGen, ChatAgent de CAMEL, MCP, OpenAI, HTTPX y Pydantic: PASS.
  FLAML avisa que su extra opcional AutoML no está instalado; no impide las importaciones.
- 20 pruebas aprobadas (`tests.txt`). La versión anterior tenía 19.
- EDA real en salida temporal: 119 documentos, cuatro PNG y estadísticas
  idénticas al snapshot. No se exige igualdad de bytes de PNG entre bibliotecas.
- SHA-256 conservado:
  `ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba`.
- Cero llamadas al LLM; esto comprueba instalación y componente I2,
  no una ejecución multiagente ni la cuota disponible de Gemini.

`verification.json` contiene el resultado de las comprobaciones;
`environment.json` identifica paquetes y plataforma. Este lock común es
evidencia de la instalación local, no reemplaza el lock que mantiene I1.

## Reproducción

Desde la raíz del repositorio, usando un entorno nuevo:

```powershell
python -m venv .local/i2-check
.local/i2-check/Scripts/python.exe -m pip install -r results/i2/revision_2026-12-01/environment-common.lock.txt
.local/i2-check/Scripts/python.exe -m pip check
.local/i2-check/Scripts/python.exe -c "import autogen, mcp, openai, httpx, pydantic; from camel.agents import ChatAgent"
.local/i2-check/Scripts/python.exe -m unittest discover -s tests -v
# Verificar EDA con salida temporal, conservando los artefactos versionados:
.local/i2-check/Scripts/python.exe -c "from pathlib import Path; import sys; from scripts import analyze_i2 as a; p=Path('data/documents.csv').resolve(); a.ROOT=Path('.local/i2-check-eda').resolve(); sys.argv=['analyze_i2','--corpus',str(p)]; a.main()"
```

La instalación local encontró una respuesta HTTP truncada al consultar el
índice de MCP. Se descargó su wheel oficial desde PyPI y se comprobó su
SHA-256 contra la metadata de PyPI, manteniendo HTTPS. No se incluyó el wheel
en Git ni se cambiaron índices o controles TLS. El resto se resolvió con pip.

## Coordinación pendiente

- Ratificación de Farid publicada en A03:
  https://github.com/KiritoHyrules/thesisagent/issues/4#issuecomment-7312940237.
- Revisión de PR #20 publicada como REQUEST_CHANGES sobre `f61434a`:
  https://github.com/KiritoHyrules/thesisagent/pull/20#pullrequestreview-6132336255.
  Detalle en `results/decisions/I2_REVISION_PR20.md`.
- Estas correcciones se entregan en la misma rama de PR #18 para nueva revisión.
- No se aprobó ni fusionó ningún PR, ni se cerraron tarjetas.
- La relevancia humana, integración y experimentos siguen pendientes; no se accedió al holdout.
