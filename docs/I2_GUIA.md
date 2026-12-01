# I2 Datos y analítica

Implementación de Farid en `FaridBranch`, presentada en PR #18. Es candidata a revisión, no una entrega integrada del sistema multiagente. Farid ratificó A03 en el issue #4 (comentario 7312940237). Las firmas de `DataEngine` conservan el contrato del plan operativo. A01 de I1 ya está integrada en main; A02 de I3 está en revisión en PR #20. Esta corrección no modifica sus módulos.

## Resultado del snapshot

Consulta del 30 de noviembre de 2026: 125 registros extraídos, 6 excluidos por alcance, 0 duplicados por las claves comprobadas y 119 admitidos. Se incluyen 105 artículos de OpenAlex y 14 tesis UNI obtenidas de ALICIA. FIIS aporta 9 líneas de Ingeniería de Sistemas, expresamente preliminares. `data/sample_documents.csv` contiene 8 registros por fuente documental.

Categorías operativas: IA 42, analítica de datos 37 e ingeniería de software 40. La etiqueta corresponde a la consulta de obtención, no a una clasificación experta ni a una línea oficial. Los artículos se buscaron entre 2020 y el corte 2026-11-30; las tesis no tienen ese filtro y cubren también años anteriores. El muestreo es de conveniencia y favorece los primeros resultados del proveedor.

Hay 73 registros sin resumen (61,34%), 16 sin DOI y 8 sin institución. No faltan IDs, títulos, tipos, URLs ni fuentes. La ausencia de resumen combina indisponibilidad y omisión deliberada por licencia; no debe interpretarse enteramente como defecto de la fuente. Los 105 artículos están en inglés y las 14 tesis en español. Esta asimetría limita las consultas exclusivamente en español.

## Instalación y comandos

Desde la raíz, con Python 3.12:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-i2.lock.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m scripts.analyze_i2
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

`requirements-i2.txt` identifica dependencias directas. `requirements-i2.lock.txt` fija sus dependencias transitivas para Python 3.12. La revisión del 1 de diciembre alinea NumPy 1.26.4, pandas 2.3.3, SciPy 1.17.1 y Pillow 10.4.0 con A03; también baja ContourPy a 1.3.3 porque 1.4.0 exige NumPy 2. No se modificó `requirements.txt` de I1: I1 mantiene el lock común. Los paquetes de generación de Word/PowerPoint son herramientas de autoría, no dependencias del sistema.

`results/i2/revision_2026-12-01/` registra una instalación nueva de 73 paquetes con AutoGen 0.2.40, CAMEL 0.2.80 y MCP 1.30.0, junto a I2. Es evidencia local de compatibilidad, no reemplaza el lock común de I1. Python local: 3.12.10; la comprobación de I1 fue con 3.12.16. La revisión conserva los datos, gráficos y documentos originales; las regeneraciones de verificación se hicieron en una carpeta temporal.

La consulta y el EDA funcionan offline sobre el CSV entregado. Para obtener las fuentes de nuevo:

```powershell
.\.venv\Scripts\python.exe -m scripts.collect_i2
```

Sin `--refresh` reutiliza respuestas en `.local/i2_sources/` cuando existen. Esa caché está ignorada y no se publica. En un clon sin caché descarga un snapshot nuevo, que puede diferir. `--refresh` vuelve a consultar explícitamente y cambia los datos de trabajo: conservar el snapshot evaluado antes de usarlo. Para reproducir el análisis de este snapshot basta el CSV versionado y su SHA-256, sin red.

Las consultas son acotadas, secuenciales y con timeout de 30 segundos. Un fallo se registra; no hay reintentos ilimitados. Si no se obtiene ningún registro, se conserva el corpus anterior. Si una fuente falla parcialmente, comprobar `errors` y cobertura del manifiesto antes de aceptar los datos. No se desactiva HTTPS. El acceso inicial con `requests` encontró problemas del almacén certifi; `urllib` con certificados del sistema funcionó.

## Uso por I1 e I3

```python
from src.data_engine import DataEngine

engine = DataEngine('data/documents.csv')
hits = engine.retrieve('aprendizaje automático detección anomalías', k=5)
stats = engine.corpus_stats()
topic = engine.topic_stats('software testing')
record = engine.get_document(hits[0]['document_id']) if hits else None
```

Construir una instancia por lote. El constructor carga y valida el CSV y ajusta TF-IDF. `retrieve` solo transforma la consulta: nunca modifica el corpus o el vocabulario. Retorna exactamente document_id, title, year, abstract, url y score. El año desconocido y el resumen ausente se serializan como null. `get_document` devuelve una copia de los campos CSV, o None si no existe.

Configuración de recuperación: minúsculas, normalización de acentos, tokens de dos o más caracteres, unigramas y bigramas, TF sublineal, IDF suavizado y normalización L2. Se conservan las palabras funcionales; no hay traducción, embeddings, stemming ni expansión de sinónimos. `IA` y `machine learning` no son equivalentes automáticamente. Las palabras clave institucionales pueden contener URIs de clasificación, limitación de esta primera versión.

La similitud coseno se ordena de mayor a menor, con desempate exacto por ID. Se excluye score cero. Consulta vacía o fuera del vocabulario produce `[]`. `k` debe ser un entero positivo, no booleano. Corpus vacío, encabezados incompatibles, filas incompletas, tipos inválidos, URLs mal formadas, años inválidos, IDs duplicados o vocabulario vacío producen ValueError identificado. Archivos inexistentes producen FileNotFoundError.

`corpus_stats` incluye conteos, faltantes, distribuciones, vocabulario y hash. `topic_stats` cuenta todos los documentos con coseno positivo, no solo top 5; su denominador es el total del corpus. Sus conteos no prueban relevancia humana. Ambas configuraciones experimentales deben usar el mismo motor y snapshot.

## Evidencia y evaluación pendiente

`results/i2/` contiene tablas CSV, estadísticas JSON, consultas reales, exclusiones, entorno y resultados de pruebas. `results/figures/i2/` contiene cuatro PNG reproducibles. `data/document_provenance.json` conserva la relación ID/fuente/licencia/enlace primario. El manifiesto registra búsquedas, fechas, respuestas y hash.

Las fichas ALICIA se consultaron individualmente; los registros OpenAlex provienen de respuestas reales de su API. No se verificó exhaustivamente cada destino del editor o handle y un enlace no implica acceso al dataset de una tesis. Los resúmenes de tesis no se copiaron. Los de artículos solo se incluyen cuando OpenAlex informa una ubicación con licencia cc-by, cc0 o public-domain; conservar la atribución y comprobar la licencia original antes de publicación externa.

`relevance_template.csv` contiene resultados de tres consultas de desarrollo I2, con casillas de relevancia vacías. Copiarlo a un archivo de evaluación propio antes de llenarlo; el generador reemplaza únicamente la plantilla. Farid e I3 deben juzgar relevancia de manera independiente y registrar discrepancias. Precision@5 = relevantes entre los primeros cinco / 5; posiciones vacías valen cero. No se ha calculado una cifra sin juicios humanos. Los ejemplos vacíos/OOV son controles de lógica, no holdout ni tasa de fallos naturales.

## Explicación para la exposición

1. Las fuentes aportan antecedentes, no respuestas prefabricadas. Cada ID permite rastrear un documento.
2. TF-IDF da más peso a términos que distinguen documentos. Coseno compara la dirección de los vectores y permite ordenar coincidencias léxicas.
3. El EDA describe esta muestra: no representa toda la producción científica ni permite inferir tendencias poblacionales.
4. La calidad combina campos válidos, trazabilidad y revisión de pertinencia. Un CSV completo no demuestra calidad de una propuesta de tesis.
5. CRISP-ML(Q) orienta requisitos, riesgos, controles y evidencia. Su aplicación aquí es una adaptación académica.
6. I1 conecta las funciones a los agentes; I3 evalúa el sistema. La contribución I2 está disponible independientemente de un LLM.

## Borradores académicos y reproducción

Se entregan `deliverables/paper/I2_borrador.docx` y su PDF (5 páginas), y `deliverables/presentation/I2_borrador.pptx` y su PDF (9 diapositivas). El PowerPoint contiene dos gráficos nativos editables y notas para exponer. Se revisaron visualmente todas las páginas exportadas con LibreOffice 26.2.7; no se comprobó el archivo en Microsoft PowerPoint. El contenido es el aporte I2 y no reemplaza el paper integrado.

Los generadores son `scripts/build_i2_paper.py` y `scripts/build_i2_slides.mjs`. Sus textos interpretativos corresponden a este snapshot: si cambia el CSV, revisar cifras y conclusiones antes de regenerar. La autoría usa Python y Node del runtime de Codex, con `python-docx` y `@oai/artifact-tool`; no requiere instalarlos en el entorno de los agentes.

Con las rutas de ese runtime y de las habilidades Documents/Presentations disponibles:

```powershell
# Definir $i2Runtime como la carpeta dependencies del runtime de Codex;
# $i2DocumentsSkill y $i2PresentationsSkill como sus carpetas de habilidades.
& "$i2Runtime/python/python.exe" scripts/build_i2_paper.py
$env:RUNTIME_NODE_MODULES = "$i2Runtime/node/node_modules"
& "$i2Runtime/node/bin/node.exe" scripts/build_i2_slides.mjs $i2Runtime $i2PresentationsSkill
# Agregar LibreOffice y Poppler al PATH para renderizar y revisar.
& "$i2Runtime/python/python.exe" "$i2DocumentsSkill/render_docx.py" deliverables/paper/I2_borrador.docx --output_dir .local/paper_render --emit_pdf
& "$i2Runtime/python/python.exe" "$i2DocumentsSkill/render_docx.py" deliverables/presentation/I2_borrador.pptx --output_dir .local/slides_render --emit_pdf --dpi 120
```

Tras revisar las imágenes, copiar los PDF generados a sus respectivas carpetas de entrega. Los PDF actuales fueron producidos de esta forma. Los binarios de LibreOffice y los archivos temporales permanecen en `.local/`, fuera de Git.

Los CSV de datos conservan sus bytes mediante `.gitattributes`, para que la conversión automática de saltos de línea de Git no invalide el hash entre sistemas operativos. En la revisión pasaron 20 tests y `pip check` no encontró dependencias incompatibles. El test nuevo ejecuta el EDA con un corpus sintético válido sin coincidencias: la plantilla conserva sus cabeceras, no tiene filas y los cuatro gráficos se generan. Los 19 tests y el entorno del snapshot inicial permanecen como evidencia histórica.

## Pendientes de cierre del equipo

- A03: ratificación personal de Farid publicada; registro en `results/decisions/I2_PENDING_A03.md`. Falta que el coordinador integre los acuerdos y fije la congelación experimental.
- PR #20: alinear la especificación con A03 antes de aprobar; observaciones en `results/decisions/I2_REVISION_PR20.md`.
- D01–D04: revisión por otro integrante y merge; no se marcaron Done.
- Relevancia: etiquetas humanas, Precision@5 y eventual ajuste usando solo desarrollo.
- E02/E03: plantilla y enunciado originales, aportes I1/I3, experimento V03 y revisión cruzada. Los archivos actuales son borradores de I2, no la entrega final LACCEI.
- E04: clon limpio independiente y prueba del sistema integrado; un entorno aislado en esta máquina no equivale a revisión en otra computadora.
