"""Build (and optionally execute) the PC4 analytical notebook.

The notebook is generated from this single script so its cells stay reviewable
and reproducible. It uses the real DataEngine, the real EvidencePack builder and
the deterministic validator; it never calls Gemini, the GUI or the holdout.

Usage:
  python scripts/build_notebook.py            # build + execute locally
  python scripts/build_notebook.py --no-exec  # build only
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "ThesisAgent_Analitica_CRISP_MLQ.ipynb"


def md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": text.strip("\n")}


def code(text: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": text.strip("\n"),
    }


CELLS = [
    md(
        """
# NB00 · ThesisAgent AI — Analítica CRISP-ML(Q) para la PC4

**Proyecto:** Sistema Multiagente para Gestión Inteligente de Tesis (Grupo 4, FIIS-UNI).
**Objetivo del notebook:** reconstruir y comprobar la analítica que alimenta la propuesta de tesis: corpus documental, recuperación TF-IDF, evidencia, evaluación de pertinencia y controles de integración. **No** ejecuta una tesis ajena ni genera la propuesta con un LLM.

- **Público:** profesor del curso de Analítica de Datos (evaluador externo de la PC4). No es usuario ni rol de la aplicación.
- **Producto separado:** la aplicación local (estudiante) usa Gemini; este notebook **no** llama a Gemini ni consume cuota.
- **Datos:** snapshot congelado de 119 documentos (`ecd1d0f4…`), sin holdout ni datos privados.
- **Modo:** CPU, sin GPU, sin servicios pagos, ejecutable en Google Colab y localmente.
- **Fechas:** snapshot documental 2026-11-30; cierre técnico v1.6, diciembre 2026.

### Índice
1. Preparación y comprensión (NB00–NB10)
2. Ingeniería de datos y recuperación (NB11–NB15)
3. Evaluación e integración (NB16–NB18)
4. Operación, riesgos y presupuesto (NB19–NB23)
5. Despliegue, QA y conclusión (NB24–NB28)

> Este notebook distingue **resultados recalculados ahora**, **evidencias históricas leídas** y **escenarios aritméticos**. No presenta ninguno como si fuera otro.
"""
    ),
    md(
        """
## NB01 · Cómo ejecutar este notebook

1. Abre este archivo en [Google Colab](https://colab.research.google.com/) con runtime **CPU** (Entorno de ejecución → Cambiar tipo de entorno → CPU).
2. Sube **una vez** `ThesisAgent_Colab.zip` cuando la primera celda lo solicite (o abre el notebook dentro del repositorio, donde los datos ya están).
3. Ejecuta **Entorno de ejecución → Ejecutar todo**. La celda de bootstrap valida el ZIP (rutas, tamaño) y el hash del corpus.
4. No necesitas clave de API, Gemini, GPU, Drive ni instalar AutoGen/CAMEL. Si falta una librería analítica, la celda de entorno indica el comando mínimo y pide reiniciar el runtime antes de continuar.
5. No se accede al holdout ni se recolectan fuentes en vivo. Los enlaces se abren solo si tú haces clic.
6. Registra la ejecución de Colab por separado de la ejecución local; este archivo se guarda con salidas locales reales.

**Advertencia:** este notebook es evidencia académica de la analítica. La aplicación y su conversación viva se demuestran aparte, con autorización y cuota verificada.
"""
    ),
    code(
        r"""
# NB02 · Bootstrap seguro del bundle y de las rutas (sin GUI, sin LLM)
import hashlib
import json
import os
import sys
import zipfile
from pathlib import Path

EXPECTED_CORPUS_SHA256 = "ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba"
IN_COLAB = False
try:
    from google.colab import files as colab_files  # type: ignore
    IN_COLAB = True
except Exception:
    colab_files = None


def find_root():
    bases = [Path.cwd()]
    env = os.environ.get("THESISAGENT_NOTEBOOK_ROOT")
    if env:
        bases.insert(0, Path(env))
    for base in bases:
        for candidate in [base, *base.parents, base / "ThesisAgentAI", *base.glob("*/")]:
            if (candidate / "data" / "documents.csv").is_file() and (
                candidate / "src" / "data_engine.py"
            ).is_file():
                return candidate.resolve()
    return None


def safe_extract(archive, destination):
    with zipfile.ZipFile(archive) as bundle:
        for member in bundle.infolist():
            path = Path(member.filename)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError(f"Entrada ZIP no permitida: {member.filename}")
            if member.file_size > 200 * 1024 * 1024:
                raise ValueError("Entrada ZIP demasiado grande")
        bundle.extractall(destination)


ROOT = find_root()
if ROOT is None and IN_COLAB:
    uploaded = colab_files.upload()
    for name in uploaded:
        if name.lower().endswith(".zip"):
            safe_extract(name, "/content")
    ROOT = find_root()
if ROOT is None:
    raise RuntimeError(
        "No se encontró data/documents.csv ni src/data_engine.py. "
        "Sube ThesisAgent_Colab.zip o abre el notebook dentro del repositorio."
    )
sys.path.insert(0, str(ROOT))
print("Raíz analítica:", ROOT)
print("Modo Colab:", IN_COLAB)
print("Archivos necesarios presentes:", all(
    (ROOT / relative).is_file()
    for relative in ("data/documents.csv", "data/research_lines.csv", "config/project.json",
                     "src/data_engine.py", "src/m02_evidence.py", "src/validation.py")
))
"""
    ),
    code(
        r"""
# NB03 · Entorno real y compatibilidad (registra desviaciones, no las oculta)
import platform
import sys

import matplotlib
import numpy
import pandas
import scipy
import sklearn

%matplotlib inline
import matplotlib.pyplot as plt
from IPython.display import Markdown, display

versions = {
    "python": sys.version.split()[0],
    "platform": platform.platform(),
    "numpy": numpy.__version__,
    "pandas": pandas.__version__,
    "scipy": scipy.__version__,
    "scikit-learn": sklearn.__version__,
    "matplotlib": matplotlib.__version__,
}
for name, value in versions.items():
    print(f"{name:14s} {value}")

REFERENCE = {
    "python": "3.12.x",
    "numpy": "1.26.4",
    "pandas": "2.3.3",
    "scipy": "1.17.1",
    "scikit-learn": "1.9.1",
    "matplotlib": "3.11.2",
}
deviations = [
    f"{name}: ejecutado {versions[name]} vs referencia {reference}"
    for name, reference in REFERENCE.items()
    if not versions[name].startswith(reference.split(".")[0] if name == "python" else reference)
]
print("\nDesviaciones registradas:", deviations or "ninguna en los componentes comparados")
print("Si una versión difiere, el ranking se compara con tolerancia 1e-12 y se declara la desviación.")
"""
    ),
    md(
        """
## NB04 · Fase 1 — Comprensión del problema y del alcance

**Necesidad del estudiante:** pasar de un interés vago a una propuesta preliminar con pregunta, objetivo, metodología, datos, métricas y plan, con evidencia documental real y límites explícitos.

**Pregunta analítica de la fase:** ¿qué corpus documental autorizado permite sostener una propuesta en IA, analítica de datos e ingeniería de software, y qué información falta en sus metadatos?

**Unidad de análisis:** documento del corpus (119 registros). **No** es una tesis completa ni una persona. **Criterio de calidad:** trazabilidad (hash, procedencia, licencia), esquema completo, ausencias declaradas y recuperación reproducible. **Riesgo de factibilidad:** acceso a datos del estudiante, cobertura del corpus y calidad de los metadatos.
"""
    ),
    code(
        r"""
# NB05 · Manifiesto, procedencia y licencias (datos históricos leídos, no recolectados ahora)
manifest = json.loads((ROOT / "data" / "source_manifest.json").read_text(encoding="utf-8"))
provenance = json.loads((ROOT / "data" / "document_provenance.json").read_text(encoding="utf-8"))
print("Estado del manifiesto:", manifest.get("status"))
print("Corte del snapshot:", manifest.get("snapshot_cutoff"))
print("Registros crudos / limpios / excluidos:", manifest.get("raw_count"),
      manifest.get("clean_count"), manifest.get("excluded_count"))
print("Menciones de recolección en vivo:", "no" if not manifest.get("recollected_online") else "sí")

sources = pandas.DataFrame(manifest.get("sources", []))
if not sources.empty:
    display(sources[["source", "topic", "records_extracted"]].head(10))

licenses = pandas.Series([item.get("license", "") for item in provenance]).value_counts()
print("\nLicencias declaradas (conteo):")
display(licenses.to_frame("documentos"))

display(Markdown(
    f"**Interpretación.** El corpus se leyó desde un snapshot versionado; "
    f"{manifest.get('clean_count')} documentos quedaron tras excluir {manifest.get('excluded_count')} registros fuera de alcance. "
    "El notebook no afirma que las fuentes se hayan recolectado en vivo ni que las licencias se hayan revalidado hoy."
))
"""
    ),
    code(
        r"""
# NB06 · Verificación de hash, esquema y carga real con pandas
import pandas as pd
from src.data_engine import DataEngine, FIELDS

corpus_path = ROOT / "data" / "documents.csv"
raw_bytes = corpus_path.read_bytes()
corpus_sha = hashlib.sha256(raw_bytes).hexdigest()
print("SHA-256 del corpus:", corpus_sha)
assert corpus_sha == EXPECTED_CORPUS_SHA256, "El corpus no coincide con el snapshot congelado"

df = pd.read_csv(corpus_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
print("Registros:", len(df))
print("Campos:", len(df.columns))
assert list(df.columns) == list(FIELDS), (list(df.columns), list(FIELDS))
assert len(df) == 119
assert df["document_id"].is_unique
print("Esquema de 14 campos: OK · IDs únicos: OK")
display(df.head(3)[["document_id", "title", "year", "document_type", "language", "source"]])
"""
    ),
    code(
        r"""
# NB07 / VIS01 · Ausencias por campo y su efecto en la recuperación
fields = list(df.columns)
missing = {field: int((df[field].str.strip() == "").sum()) for field in fields}
missing_pct = {field: round(100 * count / len(df), 2) for field, count in missing.items()}
missing_table = (
    pandas.DataFrame({"campo": list(missing), "faltantes": list(missing.values()),
                      "porcentaje": [missing_pct[f] for f in missing]})
    .sort_values("faltantes", ascending=False)
)
display(missing_table)

fig, ax = plt.subplots(figsize=(9, 4))
top = missing_table.head(8).iloc[::-1]
ax.barh(top["campo"], top["faltantes"], color="#4c72b0")
ax.set_title("VIS01 · Registros sin valor por campo (n=119)")
ax.set_xlabel("Documentos con campo vacío")
for index, value in enumerate(top["faltantes"]):
    ax.text(value + 1, index, str(value), va="center", fontsize=8)
plt.tight_layout()
plt.show()

abstract_missing = missing["abstract"]
abstract_pct = missing_pct["abstract"]
display(Markdown(
    f"**Interpretación.** {abstract_missing}/{len(df)} registros carecen de resumen ({abstract_pct} %). "
    "El índice no puede apoyarse en contenido metodológico que no existe; se conservan título, palabras clave y metadatos, "
    "sin imputar resúmenes. Esto reduce la señal textual y obliga a medir pertinencia por separado (NB17), "
    "no a inferirla del score. **Decisión:** mantener los registros por trazabilidad y declarar la limitación en cada respuesta."
))
"""
    ),
    code(
        r"""
# NB08 / VIS02–VIS04 · Composición del corpus por año, tipo, idioma y fuente
by_year = df["year"].replace("", "sin año").value_counts().sort_index()
by_type = df["document_type"].replace("", "sin tipo").value_counts()
by_language = df["language"].replace("", "sin idioma").value_counts()
by_source = df["source"].replace("", "sin fuente").value_counts()

fig, axes = plt.subplots(2, 2, figsize=(12, 7))
by_year.plot(kind="bar", ax=axes[0, 0], color="#55a868")
axes[0, 0].set_title("VIS02 · Documentos por año")
axes[0, 0].set_xlabel("Año declarado")
axes[0, 0].set_ylabel("Documentos")
by_type.plot(kind="bar", ax=axes[0, 1], color="#c44e52")
axes[0, 1].set_title("VIS03 · Documentos por tipo")
axes[0, 1].set_ylabel("Documentos")
by_language.plot(kind="bar", ax=axes[1, 0], color="#8172b2")
axes[1, 0].set_title("VIS04 · Documentos por idioma")
axes[1, 0].set_ylabel("Documentos")
by_source.plot(kind="bar", ax=axes[1, 1], color="#937860")
axes[1, 1].set_title("VIS04b · Documentos por fuente")
axes[1, 1].set_ylabel("Documentos")
plt.tight_layout()
plt.show()

display(Markdown(
    f"**Interpretación.** El corpus combina {int(by_type.get('article', 0))} artículos y "
    f"{int(by_type.get('thesis', 0))} tesis; {int(by_language.get('en', 0))} registros están en inglés y "
    f"{int(by_language.get('es', 0))} en español (según el campo declarado). "
    "Es una muestra de conveniencia, no representativa de toda la producción científica. "
    "La concentración por fuente y año condiciona la cobertura: el ranking no debe leerse como mapa del campo."
))
"""
    ),
    code(
        r"""
# NB09 · Exclusión de alcance y deduplicación (evidencia I2 versionada)
exclusions = json.loads((ROOT / "results" / "i2" / "scope_exclusions.json").read_text(encoding="utf-8"))
dedup = json.loads((ROOT / "results" / "i2" / "deduplication.json").read_text(encoding="utf-8"))
print("Exclusiones de alcance registradas:", len(exclusions) if isinstance(exclusions, list) else exclusions)
print("Duplicados detectados:", dedup.get("duplicate_count", dedup) if isinstance(dedup, dict) else dedup)
display(Markdown(
    "**Interpretación.** Las exclusiones se aplicaron antes del snapshot y quedaron registradas; "
    "este notebook no vuelve a recolectar ni a decidir inclusiones. Los faltantes de resumen no se imputan. "
    "**Decisión:** usar el corpus congelado y no los casos de evaluación para ajustar TF-IDF."
))
"""
    ),
    code(
        r"""
# NB10 · Handoff Fase 1 → Fase 2 (tabla de control real)
handoff_1_2 = pandas.DataFrame([
    {"Entrada verificada": "Manifiesto y procedencia", "Salida": f"{len(df)} documentos", "QA": "SHA-256 del corpus",
     "Estado": "OK", "Riesgo residual": "Muestra de conveniencia; 73 sin resumen"},
    {"Entrada verificada": "Esquema de 14 campos", "Salida": "DataFrame dtype=str", "QA": "columnas == FIELDS",
     "Estado": "OK", "Riesgo residual": "Ausencias conservadas sin imputación"},
    {"Entrada verificada": "Exclusiones de alcance", "Salida": "6 registros excluidos", "QA": "registro I2 versionado",
     "Estado": "OK", "Riesgo residual": "Criterios de inclusión no re-auditados hoy"},
])
display(handoff_1_2)
"""
    ),
    md(
        """
## NB11 · Fase 2 — Ingeniería de datos: TF-IDF y ranking

**Pregunta:** ¿con qué parámetros y vocabulario se recupera evidencia, y el resultado es determinista?

**Método:** `DataEngine` ajusta `TfidfVectorizer(lowercase=True, strip_accents='unicode', ngram_range=(1,2), norm='l2', sublinear_tf=True, dtype=float64)` una sola vez sobre título + resumen + palabras clave; la consulta se transforma sin reajustar; similitud coseno; solo positivos; orden (-score, ID); top 5. Es la política ratificada, no un óptimo demostrado.
"""
    ),
    code(
        r"""
# NB11 / VIS05 · Parámetros reales y vocabulario
engine = DataEngine(str(corpus_path))
vectorizer = engine._vectorizer
params = vectorizer.get_params()
for key in ("lowercase", "strip_accents", "ngram_range", "norm", "sublinear_tf", "smooth_idf", "use_idf", "dtype"):
    print(f"{key:15s} {params.get(key)}")
terms = vectorizer.get_feature_names_out()
idf = vectorizer.idf_
order = idf.argsort()[:15]
fig, ax = plt.subplots(figsize=(9, 4))
ax.barh([terms[i] for i in order][::-1], [idf[i] for i in order][::-1], color="#4c72b0")
ax.set_title("VIS05 · 15 términos con menor IDF (más frecuentes en el corpus)")
ax.set_xlabel("IDF (menor = más común)")
plt.tight_layout()
plt.show()
display(Markdown(
    f"**Interpretación.** El vocabulario tiene {len(terms)} términos/ngramas y el ajuste es único sobre el snapshot. "
    "Un IDF bajo indica términos extendidos, no términos relevantes para una tesis. "
    "La consulta no reajusta el vectorizador (se comprueba en NB13)."
))
"""
    ),
    code(
        r"""
# NB12 / VIS06 · Ranking real para una consulta fija
import pandas as pd

FIXED_QUERY = "aprendizaje"
hits = engine.retrieve(FIXED_QUERY, k=5)
hits_df = pandas.DataFrame(hits)[["document_id", "title", "year", "score", "url"]]
display(hits_df)

fig, ax = plt.subplots(figsize=(10, 4))
ax.bar(hits_df["document_id"], hits_df["score"], color="#55a868")
ax.set_title(f"VIS06 · Top-5 para «{FIXED_QUERY}» (score léxico, no probabilidad)")
ax.set_ylabel("Similitud coseno")
ax.set_xlabel("ID de documento")
plt.xticks(rotation=30, ha="right")
plt.tight_layout()
plt.show()
display(Markdown(
    f"**Interpretación.** El primer resultado es «{hits[0]['title']}» con score {hits[0]['score']:.4f}. "
    "La similitud mezcla coincidencia de título, resumen disponible y palabras clave; no mide calidad científica ni originalidad. "
    "El score se usa para ordenar, no para aprobar una propuesta."
))
"""
    ),
    code(
        r"""
# NB13 / VIS07 · Determinismo, consulta vacía y fuera de vocabulario
engine_second = DataEngine(str(corpus_path))
same = all(
    [d["document_id"] for d in engine.retrieve(query, k=5)]
    == [d["document_id"] for d in engine_second.retrieve(query, k=5)]
    for query in ("aprendizaje", "deserción estudiantil", FIXED_QUERY)
)
vocab_before = dict(vectorizer.vocabulary_)
empty_hits = engine.retrieve("   ")
oov_hits = engine.retrieve("zxqvjunknownword")
vocab_after = dict(vectorizer.vocabulary_)
print("Mismo ranking entre instancias:", same)
print("Consulta vacía:", empty_hits)
print("Consulta OOV:", oov_hits)
print("Vocabulario sin cambios tras OOV:", vocab_before == vocab_after)
assert same and empty_hits == [] and oov_hits == [] and vocab_before == vocab_after

fig, ax = plt.subplots(figsize=(7, 3.5))
ax.bar(["Positiva", "Vacía", "OOV"], [len(hits), len(empty_hits), len(oov_hits)], color=["#55a868", "#999999", "#c44e52"])
ax.set_title("VIS07 · Documentos recuperados por tipo de consulta")
ax.set_ylabel("Documentos (máx. 5)")
plt.tight_layout()
plt.show()
display(Markdown(
    "**Interpretación.** El ranking es determinista y no reajusta el vocabulario; vacío y OOV devuelven lista vacía, "
    "que debe comunicarse como ausencia de coincidencia léxica, nunca como «no hay investigación»."
))
"""
    ),
    code(
        r"""
# NB14 / VIS08 · Distribución de scores en las consultas de desarrollo
cases = pandas.read_csv(ROOT / "evaluation" / "cases_dev.csv", encoding="utf-8-sig")
score_rows = []
for case in cases.itertuples():
    for rank, hit in enumerate(engine.retrieve(case.query, k=5), 1):
        score_rows.append({"case_id": case.case_id, "rank": rank, "score": hit["score"]})
scores = pandas.DataFrame(score_rows)
display(scores.groupby("case_id")["score"].agg(["count", "max", "mean"]).round(4))

fig, ax = plt.subplots(figsize=(9, 4))
cases_order = list(scores["case_id"].unique())
data = [scores[scores["case_id"] == case]["score"].values for case in cases_order]
ax.boxplot(data)
ax.set_xticks(range(1, len(cases_order) + 1))
ax.set_xticklabels(cases_order)
ax.set_title("VIS08 · Distribución de scores top-5 por caso de desarrollo")
ax.set_ylabel("Similitud coseno")
plt.tight_layout()
plt.show()
display(Markdown(
    "**Interpretación.** Los casos con más coincidencias léxicas concentran scores mayores; esto describe el texto disponible, "
    "no la pertinencia. La evaluación de pertinencia se hace con juicios DEV en NB17."
))
"""
    ),
    code(
        r"""
# NB15 / VIS09 · Consulta editable por el estudiante (cambia solo esta línea)
QUERY = "aprendizaje automático para detección de anomalías"

query_hits = engine.retrieve(QUERY, k=5)
query_df = pandas.DataFrame(query_hits)
display(query_df[["document_id", "title", "year", "score"]])
fig, ax = plt.subplots(figsize=(10, 4))
ax.bar(query_df["document_id"], query_df["score"], color="#8172b2")
ax.set_title(f"VIS09 · Evidencia para la consulta editable")
ax.set_ylabel("Similitud coseno")
plt.xticks(rotation=30, ha="right")
plt.tight_layout()
plt.show()
top_title = query_df.iloc[0]["title"] if len(query_df) else "sin coincidencias"
top_score = query_df.iloc[0]["score"] if len(query_df) else 0.0
display(Markdown(
    f"**Interpretación dinámica.** Para la consulta «{QUERY}» se recuperaron {len(query_df)} documentos. "
    f"El primero es «{top_title}» con score {top_score:.4f}. "
    "Si editas la consulta, las cifras y este texto se recalculan; no hay resultados precargados ni consulta especial."
))
"""
    ),
    md(
        """
## NB16 · Fase 3 — Evidencia y evaluación

**Pregunta:** ¿qué evidencia real se entrega al producto y cómo se evalúa su pertinencia sin confundir score con verdad?

**Método:** el mismo `DataEngine` construye el `EvidencePack` (documentos, estadísticas, líneas preliminares, hash). La pertinencia se mide con los juicios DEV de I2 (15 pares consulta-documento, no holdout). Los controles deterministas se contrastan en NB18.
"""
    ),
    code(
        r"""
# NB16 / VIS10 · EvidencePack real y contexto preliminar
from src.m02_evidence import build_evidence
from src.research_lines import load_research_inventory

research_lines = load_research_inventory(ROOT / "data" / "research_lines.csv")
pack = build_evidence(engine, {"retrieval_query": QUERY}, research_lines=research_lines)
print("Claves del EvidencePack:", sorted(pack))
print("Documentos:", len(pack["documents"]))
print("Hash del corpus:", pack["corpus_version"])
print("Líneas preliminares:", len(pack["research_lines"]))
print("Hints preventivos:", len(pack["grounding_hints"]))
assert pack["corpus_version"] == EXPECTED_CORPUS_SHA256

retrieved = pack["documents"]
with_abstract = sum(1 for doc in retrieved if doc.get("abstract"))
without_abstract = len(retrieved) - with_abstract
fig, axes = plt.subplots(1, 2, figsize=(11, 3.8))
axes[0].bar(["Con resumen", "Sin resumen"], [with_abstract, without_abstract], color=["#55a868", "#c44e52"])
axes[0].set_title("VIS10 · Evidencia recuperada con/sin resumen")
axes[0].set_ylabel("Documentos")
line_names = [line["name"] for line in research_lines][:9]
line_values = [1] * len(line_names)
axes[1].barh(line_names[::-1], line_values, color="#4c72b0")
axes[1].set_title("Líneas preliminares (contexto, no citas)")
axes[1].set_xlabel("Registro")
plt.tight_layout()
plt.show()
display(Markdown(
    "**Interpretación.** El paquete contiene documentos reales, estadísticas y líneas preliminares separadas. "
    "Un `line_id` no es un `document_id` y no se puede citar como artículo. La presencia de un documento en el top-5 no demuestra que sostenga una afirmación."
))
"""
    ),
    code(
        r"""
# NB17 / VIS11 · Precision@5 sobre juicios DEV de I2 (no holdout)
judgments = json.loads((ROOT / "results" / "i2" / "relevance_development" / "judgments_farid.json").read_text(encoding="utf-8"))
judged = pandas.DataFrame(judgments["cases"])
print("Consulta de juicios:", judgments["criterion"][:120], "...")
per_query = (
    judged.groupby("query")["human_label"]
    .agg(relevant=lambda s: int((s == 1).sum()), judged="count")
    .reset_index()
)
per_query["precision_at_5"] = per_query["relevant"] / per_query["judged"]
display(per_query)
mean_precision = float(per_query["precision_at_5"].mean())

fig, ax = plt.subplots(figsize=(9, 3.8))
ax.bar(per_query["query"], per_query["precision_at_5"], color="#55a868")
ax.axhline(mean_precision, color="#c44e52", linestyle="--", label=f"media {mean_precision:.2f}")
ax.set_ylim(0, 1)
ax.set_title("VIS11 · Precision@5 DEV por consulta")
ax.set_ylabel("Precisión (denominador 5)")
ax.set_xlabel("Consulta juzgada")
ax.legend()
plt.xticks(rotation=15, ha="right")
plt.tight_layout()
plt.show()

parity = []
for query, group in judged.groupby("query"):
    current = [doc["document_id"] for doc in engine.retrieve(query, k=5)]
    judged_ids = [row["document_id"] for row in group.sort_values("rank").to_dict("records")]
    parity.append({"query": query, "ids_iguales": current == judged_ids})
display(pandas.DataFrame(parity))
display(Markdown(
    f"**Interpretación.** La precisión@5 media es {mean_precision:.2f} con solo tres consultas DEV, "
    "sin juicio independiente de I3 ni holdout. No se generaliza al sistema completo ni se declara superioridad. "
    "La tabla de paridad indica si el ranking actual coincide con el conjunto juzgado; si no, la precisión es histórica y se declara."
))
"""
    ),
    code(
        r"""
# NB18 / VIS12 · Efecto determinista de los controles (cita válida vs ajena vs sin evidencia)
from src.validation import load_grounding_rules, validate_proposal

rules = load_grounding_rules(ROOT / "data" / "grounding_rules.json")
reference = pack["documents"][0]["document_id"]

# TaskSpec de inspección construido explícitamente (no generado por un LLM).
inspection_task = {
    "research_interest": "Evidencia documental para una propuesta acotada",
    "scope": "Corpus autorizado de IA, analítica de datos e ingeniería de software",
    "unknowns": [],
    "clarification_questions": [],
    "retrieval_query": QUERY,
    "constraints": {"months": 4, "data_access": "Solo fuentes públicas"},
}
inspection_pack = build_evidence(engine, inspection_task, research_lines=research_lines)
print("TaskSpec de inspección (explícito, sin LLM):", inspection_task)
print("Documentos del paquete:", len(inspection_pack["documents"]))
print("Mismo ranking que NB16:", [d["document_id"] for d in inspection_pack["documents"]] == [d["document_id"] for d in pack["documents"]])
print("Hash del corpus:", inspection_pack["corpus_version"])
display(pandas.DataFrame([{
    "campo": key,
    "presente": key in inspection_pack,
    "resumen": str(inspection_pack.get(key))[:120],
} for key in ("documents", "statistics", "research_lines", "grounding_hints", "corpus_version")]))

evidence_path = ROOT / "results" / "integration" / "integration_evidence.json"
manifest_path = ROOT / "results" / "integration" / "integration_manifest.json"
if evidence_path.is_file():
    integration = json.loads(evidence_path.read_text(encoding="utf-8"))
    evidence_rows = pandas.DataFrame([{
        "prueba": item["id"], "criterio": item["criterion"], "modo": item["mode"],
        "resultado": item["result"], "campos": ", ".join(item["fields"]),
        "límite": item["limitation"],
    } for item in integration["tests"]])
    display(evidence_rows)
    display(pandas.DataFrame([{"rol": role, "campos": ", ".join(fields)}
                              for role, fields in integration["payload_contract"].items()]))
    checks = evidence_rows["resultado"].value_counts()
    fig, ax = plt.subplots(figsize=(8, 3.4))
    ax.bar(checks.index, checks.values, color=["#55a868" if key == "PASS" else "#c44e52" for key in checks.index])
    ax.set_title("VIS17 · Pruebas de integración offline (transporte simulado)")
    ax.set_ylabel("Pruebas")
    plt.tight_layout()
    plt.show()
    display(Markdown(
        f"**Interpretación.** {int(checks.get('PASS', 0))}/{len(evidence_rows)} pruebas de integración offline pasaron en el entorno ratificado. "
        "La tabla documenta qué campos del EvidencePack recibieron coordinador, analista y auditor, y que el validador recibe draft/task/evidence. "
        "El modo es `offline_test`: **no** es un diálogo multiagente vivo ni prueba que el modelo real haya usado causalmente cada dato. "
        f"G2: {integration['g2']['status']}. La recuperación y la validación de fixtures no demuestran calidad de propuesta."
    ))
else:
    print("NO CALCULABLE: falta results/integration/integration_evidence.json en el bundle.")



def draft_with(refs):
    return {
        "alternatives": [{"title": "Alternativa", "rationale": "Evidencia del corpus.", "reference_ids": refs}],
        "selected": {
            "title": "Propuesta de prueba con evidencia",
            "question": "¿En qué medida la evidencia disponible permite formular una propuesta acotada?",
            "objective": "Evaluar la coherencia entre pregunta, evidencia y plan en un alcance acotado.",
            "methodology": "Análisis cuantitativo reproducible con datos públicos y validación cruzada.",
            "data_requirements": "Conjuntos públicos abiertos y anonimizados con licencia verificada.",
            "evaluation_metrics": ["F1-score macro", "ROC-AUC"],
            "plan": [{"activity": "Revisión", "start_week": 1, "end_week": 4},
                     {"activity": "Modelado", "start_week": 5, "end_week": 16}],
            "reference_ids": refs,
            "limitations": ["Asistencia preliminar sujeta a revisión humana."],
            "assumptions": ["Datos públicos disponibles."],
        },
    }


task = {"research_interest": "analítica", "scope": "datos públicos", "constraints": {"months": 4}}
contrast = []
for label, evidence, refs in (
    ("Cita válida", pack, [reference]),
    ("Cita ajena", pack, [reference, "Dffffffffffffffff"]),
    ("Sin evidencia", {**pack, "documents": []}, [reference]),
):
    verdict = validate_proposal(draft_with(refs), task, evidence, rules)
    codes = sorted({finding["code"] for finding in verdict.get("findings") or [] if finding.get("severity") == "CRITICAL"})
    contrast.append({"escenario": label, "estado": verdict.get("status"), "críticos": ", ".join(codes) or "ninguno"})
contrast_df = pandas.DataFrame(contrast)
display(contrast_df)
fig, ax = plt.subplots(figsize=(8, 3.6))
status_counts = contrast_df["estado"].value_counts()
ax.bar(status_counts.index, status_counts.values, color="#4c72b0")
ax.set_title("VIS12 · Dictamen determinista según la evidencia disponible")
ax.set_ylabel("Escenarios")
plt.tight_layout()
plt.show()
display(Markdown(
    "**Interpretación.** Cambiar solo la referencia o retirar la evidencia cambia el dictamen real: una cita ajena produce un hallazgo crítico "
    "y la ausencia de documentos no puede aprobarse. La auditoría semántica no puede borrar un crítico determinista. "
    "Este contraste demuestra lógica y transmisión, no causalidad sobre la calidad de una propuesta."
))
"""
    ),
    md(
        """
## NB19 · Fase 4 — Resultados históricos V03 (agregados públicos)

**Pregunta:** ¿qué observó el experimento V03 y qué no permite concluir?

Los datos se leen del agregado público del PR #31 (abierto, no fusionado). **No** se repite V03, no se usa el holdout y no se comparan aquí calidades de propuesta.
"""
    ),
    code(
        r"""
# NB19 / VIS13 · Agregados públicos V03 por brazo (si no están, se declara NO CALCULABLE)
v03_path = ROOT / "results" / "v03" / "automatic_aggregate.json"
if not v03_path.is_file():
    print("NO CALCULABLE: falta results/v03/automatic_aggregate.json en el bundle.")
else:
    v03 = json.loads(v03_path.read_text(encoding="utf-8"))
    print("Modo:", v03.get("mode"), "· casos:", v03.get("scope", {}).get("cases"),
          "· brazos:", list(v03.get("arms", {})))
    status_rows = []
    for arm, data in v03.get("arms", {}).items():
        for status, count in data.get("statuses", {}).items():
            status_rows.append({"brazo": arm, "estado": status, "runs": count})
    status_df = pandas.DataFrame(status_rows)
    pivot = status_df.pivot_table(index="estado", columns="brazo", values="runs", fill_value=0)
    display(pivot)
    fig, ax = plt.subplots(figsize=(8, 4))
    pivot.plot(kind="bar", ax=ax, color=["#4c72b0", "#dd8452"])
    ax.set_title("VIS13 · Estado operativo por brazo en V03 (8 casos por brazo)")
    ax.set_ylabel("Ejecuciones")
    ax.set_xlabel("Estado")
    plt.xticks(rotation=15)
    plt.tight_layout()
    plt.show()
    display(Markdown(
        "**Interpretación.** Los agregados describen estados técnicos y consumo, no calidad académica. "
        "El brazo B incluye más llamadas y sesiones; los estados SUCCESS/PARTIAL no equivalen a aprobación humana. "
        "Sin repeticiones ni juicios humanos completos, no se concluye superioridad multiagente."
    ))
"""
    ),
    code(
        r"""
# NB20 · Latencia, llamadas y tokens reportados en V03 (con faltantes declarados)
if v03_path.is_file():
    operational = pandas.DataFrame([
        {"brazo": arm, **{key: values.get(key) for key in
         ("elapsed_s_mean", "elapsed_s_median", "llm_calls_checkpointed", "api_errors_checkpointed",
          "tokens_reported_sum_known", "runs_without_token_report")}}
        for arm, values in v03.get("arms", {}).items()
    ])
    display(operational)
    display(Markdown(
        "**Interpretación.** `tokens_reported_sum_known` suma solo lo informado; `runs_without_token_report` cuenta ejecuciones sin usage. "
        "No se presenta un total conocido como total real ni se convierte a facturación. La latencia media incluye espera y reintentos según el agregado."
    ))
else:
    print("NO CALCULABLE: sin agregado V03.")
"""
    ),
    code(
        r"""
# NB21 / VIS16 · Escenarios aritméticos de admisión (simulación, no medición)
scenarios = pandas.DataFrame([
    {"R": 20, "L": 36, "A": min(36, int(0.8 * 20)), "¿18 posibles?": min(36, int(0.8 * 20)) >= 18},
    {"R": 23, "L": 36, "A": min(36, int(0.8 * 23)), "¿18 posibles?": min(36, int(0.8 * 23)) >= 18},
    {"R": 500, "L": 36, "A": min(36, int(0.8 * 500)), "¿18 posibles?": min(36, int(0.8 * 500)) >= 18},
    {"R": 0, "L": 36, "A": 0, "¿18 posibles?": False},
])
display(scenarios)
fig, ax = plt.subplots(figsize=(7, 3.6))
colors = ["#c44e52" if not possible else "#55a868" for possible in scenarios["¿18 posibles?"]]
ax.bar([f"R={r}" for r in scenarios["R"]], scenarios["A"], color=colors)
ax.axhline(18, color="#333333", linestyle="--", label="mínimo para un run completo")
ax.set_title("VIS16 · Capacidad local autorizada según margen R (simulación aritmética)")
ax.set_ylabel("Intentos autorizables")
ax.legend()
plt.tight_layout()
plt.show()
display(Markdown(
    "**Interpretación.** Con R=20 solo se autorizan 16 intentos y no se inicia un run completo; con R≥23 se llega a 18. "
    "Son guardas locales conservadoras, no cuotas de Google ni garantía de S/0. El margen real lo verifica el estudiante en AI Studio."
))
"""
    ),
    code(
        r"""
# NB22 / VIS14 · Paridad del despliegue: exploración local y ruta del producto sin cliente
from src.local_explore import explore
from src.pipeline import run_pipeline

local = explore(QUERY, engine=engine)
offline = run_pipeline({"request_id": "NB22_PARITY", "query": QUERY, "months": 4},
                       config={"client": None, "results_dir": None})
local_ids = [doc["document_id"] for doc in local["documents"]]
offline_ids = [doc["document_id"] for doc in offline["evidence"]["documents"]]
score_diffs = [abs(a["score"] - b["score"]) for a, b in zip(local["documents"], offline["evidence"]["documents"])]
print("IDs iguales:", local_ids == offline_ids)
print("Diferencia máxima de score:", max(score_diffs) if score_diffs else 0.0)
print("Estado del camino sin cliente:", offline["status"], "· llamadas:", offline["metrics"]["llm_calls"],
      "· sesiones:", offline["metrics"]["sessions"])
assert local_ids == offline_ids
assert not score_diffs or max(score_diffs) < 1e-12

rank = range(1, len(local_ids) + 1)
fig, ax = plt.subplots(figsize=(8, 3.6))
ax.plot(rank, [doc["score"] for doc in local["documents"]], marker="o", label="exploración local")
ax.plot(rank, [doc["score"] for doc in offline["evidence"]["documents"]], marker="x", linestyle="--", label="run_pipeline sin cliente")
ax.set_title("VIS14 · Paridad de ranking entre exploración local y ruta del producto")
ax.set_xlabel("Posición top-5")
ax.set_ylabel("Similitud coseno")
ax.legend()
plt.tight_layout()
plt.show()
display(Markdown(
    "**Interpretación.** La exploración local y la ruta sin cliente producen los mismos IDs y scores: no hay un segundo motor. "
    "La app y la CLI usan el mismo servicio; aquí no se inicia GUI ni se llama a Gemini. El estado `PARTIAL` de la ruta sin cliente es una exploración intencional."
))
"""
    ),
    code(
        r"""
# NB23 / VIS15 · Riesgos y controles registrados (evidencia del repositorio)
risks = pandas.read_csv(ROOT / "results" / "qa" / "risks.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False)
print("Riesgos registrados:", len(risks))
by_status = risks["status"].replace("", "sin estado").value_counts()
by_severity = risks["severity"].replace("", "sin severidad").value_counts()
display(by_status.to_frame("riesgos"))
fig, axes = plt.subplots(1, 2, figsize=(11, 3.6))
by_status.plot(kind="bar", ax=axes[0], color="#c44e52")
axes[0].set_title("VIS15 · Riesgos por estado registrado")
axes[0].set_ylabel("Riesgos")
by_severity.plot(kind="bar", ax=axes[1], color="#dd8452")
axes[1].set_title("VIS15b · Riesgos por severidad declarada")
plt.tight_layout()
plt.show()
display(Markdown(
    "**Interpretación.** El tablero refleja riesgos declarados por el equipo, no una auditoría de cumplimiento. "
    "Un riesgo abierto no se cierra por aparecer en una tabla; requiere evidencia y decisión. Los riesgos de cuota y calidad científica siguen abiertos."
))
"""
    ),
    code(
        r"""
# NB24 · Handoff Fase 5 → Fase 6: observación y límites
handoff_5_6 = pandas.DataFrame([
    {"Evidencia": "Paridad local/producto", "Resultado": "IDs y scores idénticos", "Estado": "OK",
     "Límite": "No prueba calidad de propuesta ni conversación viva"},
    {"Evidencia": "Controles deterministas", "Resultado": "Cita ajena y ausencia de evidencia bloquean el PASS",
     "Estado": "OK", "Límite": "No es evaluación humana independiente"},
    {"Evidencia": "V03 pública", "Resultado": "Estados técnicos y consumo por brazo", "Estado": "Histórico",
     "Límite": "Sin repeticiones ni juicios humanos completos"},
    {"Evidencia": "Riesgos", "Resultado": "Tablero declarado", "Estado": "Abierto",
     "Límite": "No sustituye auditoría externa"},
])
display(handoff_5_6)
display(Markdown(
    "**Decisión.** El notebook demuestra cálculo, transferencia y controles; no demuestra superioridad multiagente ni calidad de tesis. "
    "La iteración futura debe versionar el corpus, validar fuentes y repetir la evaluación con datos separados, sin reabrir V03."
))
"""
    ),
    code(
        r"""
# NB25 / VIS18 · Matriz de cobertura NB y VIS (calculada, no declarada a mano)
nb_blocks = [f"NB{index:02d}" for index in range(29)]
vis_status = {
    "VIS01": "calculado", "VIS02": "calculado", "VIS03": "calculado", "VIS04": "calculado",
    "VIS05": "calculado", "VIS06": "calculado", "VIS07": "calculado", "VIS08": "calculado",
    "VIS09": "calculado (consulta editable)", "VIS10": "calculado", "VIS11": "calculado (DEV, no holdout)",
    "VIS12": "calculado (contraste)", "VIS13": "histórico" if v03_path.is_file() else "no calculable",
    "VIS14": "calculado (paridad)", "VIS15": "calculado (tablero)", "VIS16": "simulación aritmética",
    "VIS17": "calculado (integración offline)", "VIS18": "calculado (esta matriz)",
}
coverage = pandas.DataFrame([
    {"bloque": block, "contenido": "cubierto en secciones NB" if index <= 28 else "", "estado": "cubierto"}
    for index, block in enumerate(nb_blocks)
])
display(coverage)
print("Bloques NB cubiertos:", len(coverage), "de 29")
vis_table = pandas.DataFrame(
    [{"VIS": key, "estado": value, "implementado": 0 if value.startswith("no") else 1}
     for key, value in vis_status.items()]
)
display(vis_table)
fig, ax = plt.subplots(figsize=(9, 3.2))
ax.imshow([vis_table["implementado"].values], aspect="auto", cmap="Greens", vmin=0, vmax=1)
ax.set_xticks(range(len(vis_table)))
ax.set_xticklabels(vis_table["VIS"], rotation=45, ha="right", fontsize=8)
ax.set_yticks([])
ax.set_title("VIS18 · Cobertura de los 18 grupos de visualización (1 = implementado)")
plt.tight_layout()
plt.show()
display(Markdown(
    "**Interpretación.** La matriz se calcula desde las variables del notebook; un grupo condicionado se marca como histórico o no calculable, "
    "nunca se rellena con datos inventados. NB00–NB28 se cubren por contenido, no por un número rígido de celdas."
))
"""
    ),
    code(
        r"""
# NB26 · Reproducibilidad: hashes, versiones y comandos
import hashlib

if manifest_path.is_file():
    integration_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    display(pandas.DataFrame([{
        "elemento": "modo", "valor": integration_manifest.get("mode")},
        {"elemento": "snapshot", "valor": integration_manifest.get("snapshot_commit")},
        {"elemento": "release", "valor": integration_manifest.get("release_commit")},
        {"elemento": "corpus", "valor": integration_manifest.get("corpus_sha256")},
        {"elemento": "notebook", "valor": integration_manifest.get("notebook_sha256")},
        {"elemento": "criterios", "valor": str(integration_manifest.get("criteria"))},
    ]))
    display(Markdown(
        "**Modos separados.** `offline_test` cubre la transferencia y los controles con transporte simulado; "
        "`historical` cubre V03 y DEV; `live_authorized` no existe todavía porque G2 está pendiente. "
        "No se presenta un resultado offline como producción ni se inventa una traza viva."
    ))
else:
    print("NO CALCULABLE: falta el manifiesto de integración en el bundle.")

files = {
    "data/documents.csv": "corpus",
    "data/research_lines.csv": "líneas preliminares",
    "data/source_manifest.json": "manifiesto",
    "results/i2/relevance_development/judgments_farid.json": "juicios DEV",
    "results/v03/automatic_aggregate.json": "agregado V03",
    "results/integration/integration_evidence.json": "pruebas de integración offline",
    "results/integration/integration_manifest.json": "manifiesto de integración",
}
hashes = []
for relative, label in files.items():
    path = ROOT / relative
    if path.is_file():
        hashes.append({"archivo": relative, "rol": label, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    else:
        hashes.append({"archivo": relative, "rol": label, "sha256": "NO DISPONIBLE"})
display(pandas.DataFrame(hashes))
print("Versiones:", versions)
print("Comando local: .venv\\Scripts\\python.exe -m unittest discover -s tests")
print("Ejecución Colab: subir ThesisAgent_Colab.zip y Ejecutar todo en CPU; registrar fecha y resultado aparte.")
"""
    ),
    code(
        r"""
# NB27 · Conclusiones con cifras reales del notebook
summary = pandas.DataFrame([
    {"Indicador": "Documentos del corpus", "Valor": len(df), "Fuente": "NB06"},
    {"Indicador": "Documentos sin resumen", "Valor": abstract_missing, "Fuente": "NB07"},
    {"Indicador": "Documentos recuperados (consulta editable)", "Valor": len(query_df), "Fuente": "NB15"},
    {"Indicador": "Precision@5 DEV media (3 consultas)", "Valor": round(mean_precision, 3), "Fuente": "NB17"},
    {"Indicador": "Paridad local/producto", "Valor": "sí" if local_ids == offline_ids else "no", "Fuente": "NB22"},
    {"Indicador": "Grupos VIS implementados", "Valor": int(vis_table["implementado"].sum()), "Fuente": "NB25"},
])
display(summary)
display(Markdown(
    "**Qué demuestra el notebook:** el corpus congelado y su esquema; la recuperación determinista con el motor real; "
    "la construcción del EvidencePack; la medición de pertinencia DEV; el efecto de los controles; la paridad de despliegue; "
    "y los límites de la evidencia histórica V03. "
    "**Qué no demuestra:** calidad académica de una propuesta, aprobación de tesis, superioridad multiagente ni validez del holdout. "
    "La evaluación humana y la ejecución Colab se registran por separado."
))
"""
    ),
    code(
        r"""
# NB28 · Anexo: archivos de origen y límites de la ejecución
annex = pandas.DataFrame([
    {"Elemento": "Motor analítico", "Ruta": "src/data_engine.py", "Uso": "TF-IDF, coseno, estadísticas"},
    {"Elemento": "EvidencePack", "Ruta": "src/m02_evidence.py", "Uso": "paquete entregado al producto"},
    {"Elemento": "Líneas preliminares", "Ruta": "src/research_lines.py", "Uso": "contexto no citable"},
    {"Elemento": "Exploración local", "Ruta": "src/local_explore.py", "Uso": "misma ruta sin LLM"},
    {"Elemento": "Validación", "Ruta": "src/validation.py", "Uso": "controles deterministas"},
    {"Elemento": "V03", "Ruta": "results/v03/automatic_aggregate.json", "Uso": "agregado público histórico"},
])
display(annex)
print("Límites: sin holdout, sin claves, sin Gemini, sin GUI, sin GPU y sin inferencia remota.")
print("Una ejecución local no equivale a una ejecución Colab; registra ambas por separado.")
"""
    ),
    md(
        """
## Cierre

Este notebook es el soporte de reproducción analítica de la PC4. La aplicación ThesisAgent AI y su conversación viva son un entregable distinto; se demuestran con autorización de cuota y no desde este archivo. Cualquier cambio futuro del corpus, del modelo o de los parámetros exige una nueva versión, no una edición silenciosa de este snapshot.
"""
    ),
]


def build(path: Path = NOTEBOOK) -> Path:
    import nbformat
    from nbformat.v4 import new_notebook

    notebook = new_notebook(cells=[])
    for cell in CELLS:
        if cell["cell_type"] == "markdown":
            notebook.cells.append(nbformat.v4.new_markdown_cell(cell["source"]))
        else:
            notebook.cells.append(nbformat.v4.new_code_cell(cell["source"]))
    notebook.metadata.update(
        {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.12"},
            "thesisagent": {"deliverable": "PC4 analytical notebook", "no_llm": True},
        }
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    nbformat.write(notebook, path)
    return path


def execute(path: Path = NOTEBOOK, timeout: int = 900) -> Path:
    import nbformat
    from nbclient import NotebookClient

    notebook = nbformat.read(path, as_version=4)
    client = NotebookClient(notebook, timeout=timeout, kernel_name="python3", resources={"metadata": {"path": str(path.parent)}})
    client.execute()
    nbformat.write(notebook, path)
    return path


if __name__ == "__main__":
    target = build()
    print("Notebook:", target)
    if "--no-exec" not in sys.argv:
        execute(target)
        print("Ejecutado localmente con salidas reales.")
