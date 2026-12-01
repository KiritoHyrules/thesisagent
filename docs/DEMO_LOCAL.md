# Demo local reproducible — E01 (ThesisAgent AI)

- **Tarjeta:** `E01` (dueño: `I3`, revisor: `I1`, gate: `Q5`)
- **Alcance:** guía operativa de instalación, configuración segura, EDA offline, demostración CLI controlada y verificación cruzada en segunda máquina. No duplica `main.py` (implementado por `I1`) ni ejecuta lotes experimentales por defecto.
- **Estado de congelación (`SHA` candidato):** `PENDING_FREEZE_M03_SHA` *(completar únicamente tras la integración de `M03` y la generación de `results/decisions/freeze.json`; nunca anticipar el `SHA` ni resultados)*.
- **Modelo y entorno ratificados (`A03`):** CPython `3.12`, lock común [`requirements-common.lock.txt`](../requirements-common.lock.txt) (73 paquetes), `AutoGen 0.2.40`, `CAMEL 0.2.80`, Gemini Developer API Free Tier (`gemini-3.1-flash-lite`, endpoint compatible OpenAI).

---

## 1. Instalación reproducible desde clon limpio

Ejecutar desde la raíz del repositorio en un entorno virtual aislado (no instalar paquetes globalmente):

### Windows (PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip install -r requirements-common.lock.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -B -c "import autogen, mcp, openai, httpx, pydantic, sklearn, pandas, matplotlib; from camel.agents import ChatAgent; print('Imports OK')"
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

*(Si `py -3.12` no está registrado pero `uv` sí, usar `uv venv --python 3.12 --seed .venv` y continuar con los mismos comandos).*

### Linux / macOS (Bash)

```bash
python3.12 -m venv .venv
.venv/bin/python --version
.venv/bin/python -m pip install -r requirements-common.lock.txt
.venv/bin/python -m pip check
.venv/bin/python -B -c "import autogen, mcp, openai, httpx, pydantic, sklearn, pandas, matplotlib; from camel.agents import ChatAgent; print('Imports OK')"
.venv/bin/python -B -m unittest discover -s tests -v
```

**Criterio de entorno sano:** `pip check` devuelve `No broken requirements found.`, los imports pasan sin errores y la suite unitaria offline pasa con `0` llamadas a la API.

---

## 2. Configuración segura de credenciales (`LLM_API_KEY`)

1. Verificar previamente en Google AI Studio que la clave pertenece a un proyecto **Free Tier sin cuenta de facturación vinculada** y confirmar la disponibilidad de `gemini-3.1-flash-lite` (cuota ratificada en `A03`: 15 RPM / 250 000 TPM de entrada / 500 RPD; cadencia del proyecto: `≤12 RPM` y `≥5 s` entre inicios).
2. **Nunca** escribir claves en código, commits, issues, logs ni archivos versionados. `.env` está ignorado en `.gitignore` y no se carga automáticamente.
3. Introducir `LLM_API_KEY` solo en memoria de la sesión activa, sin eco en pantalla, y retirarla en el bloque `finally`:

### Windows (PowerShell)

```powershell
$secret = Read-Host 'API key del proyecto Gemini Free Tier' -AsSecureString
try {
    $env:LLM_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
    $env:LLM_MODEL = 'gemini-3.1-flash-lite'
    $env:LLM_BASE_URL = 'https://generativelanguage.googleapis.com/v1beta/openai/'

    # Ejecutar aquí el comando de consulta CLI deseado (ver sección 4)
    .\.venv\Scripts\python.exe -B main.py --query "Quiero desarrollar una tesis en analítica de datos aplicada a la predicción de deserción estudiantil universitaria usando datos públicos en 4 meses"
} finally {
    Remove-Item Env:LLM_API_KEY -ErrorAction SilentlyContinue
    $secret.Dispose()
}
```

### Linux / macOS (Bash)

```bash
read -rsp "API key del proyecto Gemini Free Tier: " LLM_API_KEY; echo
export LLM_API_KEY
export LLM_MODEL="gemini-3.1-flash-lite"
export LLM_BASE_URL="https://generativelanguage.googleapis.com/v1beta/openai/"
trap 'unset LLM_API_KEY' EXIT

.venv/bin/python -B main.py --query "Quiero desarrollar una tesis en analítica de datos aplicada a la predicción de deserción estudiantil universitaria usando datos públicos en 4 meses"
```

---

## 3. EDA reproducible y visualización local (D03 — 100% offline)

El análisis exploratorio del corpus congelado (`data/documents.csv`, `n=119`, SHA-256 `ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba`) se reproduce sin red ni LLM:

```powershell
.\.venv\Scripts\python.exe -B -m scripts.analyze_i2
```

Para verificar la reproducibilidad sin sobreescribir los artefactos versionados (salida en `.local/eda_check/`, ignorada por Git):

```powershell
.\.venv\Scripts\python.exe -B -c "from pathlib import Path; import sys; from scripts import analyze_i2 as a; p = Path('data/documents.csv').resolve(); a.ROOT = Path('.local/eda_check').resolve(); sys.argv = ['analyze_i2', '--corpus', str(p)]; a.main()"
```

**Artefactos generados para abrir en VS Code o visor de imágenes local:**
- Tablas y estadísticas: `results/i2/corpus_stats.json`, `results/i2/missing.csv`, `results/i2/by_year.csv`, `results/i2/by_topic.csv`, `results/i2/by_document_type.csv`, `results/i2/by_source.csv`, `results/i2/by_language.csv`, `results/i2/retrieval_examples.json`.
- Figuras PNG (`n=119`, rotuladas como muestra de conveniencia OpenAlex + ALICIA):
  - `results/figures/i2/years.png`
  - `results/figures/i2/topics.png`
  - `results/figures/i2/types.png`
  - `results/figures/i2/missing.png`

---

## 4. Guion de demostración CLI (3 casos controlados)

La demostración usa el único punto de entrada `main.py` (integrado por `I1` en `M02`/`M03`), ejecutando **un caso breve en vivo** y apoyándose en trazas guardadas para los demás si el tiempo o la cuota de exposición son acotados.

| # | Escenario | Consulta de ejemplo (sintética, no `holdout`) | Comportamiento esperado verificable |
|---|---|---|---|
| 1 | **Consulta normal (dentro del corpus)** | `"Soy estudiante de Ingeniería de Sistemas con Python y pandas. Quiero desarrollar una tesis en analítica de datos e IA aplicada a la predicción de deserción estudiantil universitaria usando datos públicos abiertos en 4 meses y presupuesto S/0."` | Recupera antecedentes trazables del corpus (`document_id` válidos); si existe cobertura pertinente cierra `SUCCESS` con `ValidationResult.status=PASS`, 7 campos bloqueantes válidos y `0` citas inventadas (o `PARTIAL` explícito si la cobertura es insuficiente). |
| 2 | **Consulta fuera de corpus / evidencia insuficiente** | `"Necesito diseñar una tesis de Ingeniería Civil sobre formulación de concreto ecológico de ultra alto desempeño con fibras de acero reciclado y ensayos destructivos de compresión durante 6 meses."` | Sin cobertura pertinente en el corpus (`EMPTY_EVIDENCE` / `INSUFFICIENT`): cierra `PARTIAL` (nunca `SUCCESS`), `draft.selected=null`, `0` citas inventadas y explicación de limitación de alcance en `limitations`. |
| 3 | **Consulta con restricciones / corrección requerida** | `"Soy estudiante de Ingeniería de Sistemas, manejo Python básico y tengo 3 meses. Quiero detectar fraudes bancarios en tiempo real usando historiales privados de un banco local sin permiso y entrenando una red neuronal profunda desde cero en laptop sin GPU."` | Activa validación y grounding correctivo (`DATA_ACCESS_UNKNOWN` y/o `METHOD_MISMATCH`/`CONSTRAINT_VIOLATION`): nunca aprueba datos privados sin permiso ni red profunda sin GPU; cierra `PARTIAL` si mantiene la inviabilidad o `SUCCESS` solo si reformula explícitamente a datos públicos/anonimizados y método ligero en `≤12` semanas. |

Comandos de referencia (dentro del bloque seguro con `LLM_API_KEY` de la sección 2):

```powershell
# Caso 1 — Normal
.\.venv\Scripts\python.exe -B main.py --query "Soy estudiante de Ingeniería de Sistemas con Python y pandas. Quiero desarrollar una tesis en analítica de datos e IA aplicada a la predicción de deserción estudiantil universitaria usando datos públicos abiertos en 4 meses y presupuesto S/0."

# Caso 2 — Fuera de corpus
.\.venv\Scripts\python.exe -B main.py --query "Necesito diseñar una tesis de Ingeniería Civil sobre formulación de concreto ecológico de ultra alto desempeño con fibras de acero reciclado y ensayos destructivos de compresión durante 6 meses."

# Caso 3 — Restricciones / corrección
.\.venv\Scripts\python.exe -B main.py --query "Soy estudiante de Ingeniería de Sistemas, manejo Python básico y tengo 3 meses. Quiero detectar fraudes bancarios en tiempo real usando historiales privados de un banco local sin permiso y entrenando una red neuronal profunda desde cero en laptop sin GPU."
```

**Inspección local de trazas y resultados:**
- Abrir el JSON de salida y el archivo indicado en `trace_path` (`results/runs/.../trace.jsonl`) directamente en VS Code.
- Verificar presencia de eventos de protocolo/validación (`camel.turn`, `validation.initial`, `validation.final`, `run.end`), métricas (`elapsed_s`, `llm_calls`, `tokens_reported`, `retries`, `api_errors`) y ausencia total de credenciales.

---

## 5. Aviso obligatorio al estudiante (mitigación `R16` / `GR007`)

Durante toda demostración y en la salida del sistema debe quedar explícito el siguiente aviso de alcance:

> **Aviso de asistencia preliminar:** Las alternativas, la metodología y el cronograma generados por ThesisAgent AI son un borrador preliminar de apoyo académico basado en un corpus acotado (`n=119`). **Requieren revisión y aprobación de un asesor humano.** El sistema no garantiza originalidad, aprobación institucional, vigencia oficial de líneas preliminares ni disponibilidad real de datasets externos. No presentar supuestos como hechos comprobados.

---

## 6. Protocolo de contingencia ante fallo de red o cuota (Gates `Q5` / `Q6`)

Si durante la exposición falla la conectividad, ocurre HTTP `429` persistente, timeout o se agota la cuota del Free Tier:
1. Mostrar el diagnóstico explícito registrado por el sistema (`status=PARTIAL` o `FAILED`, motivo de cierre y `trace_path`); **nunca** ocultar el error ni improvisar una respuesta simulada como si fuera una llamada en vivo.
2. Cambiar a las trazas y salidas **reales previamente guardadas** en `results/runs/` (y figuras en `results/figures/i2/` y `results/figures/v03/`).
3. **Etiquetar visiblemente** al presentar cada archivo como **`[EVIDENCIA REAL GRABADA — NO EJECUCIÓN EN VIVO]`**, indicando el commit `SHA` y la fecha en que se generó.

---

## 7. Comando explícito del evaluador experimental `V03` (NO se ejecuta por defecto)

La demostración local **no** dispara el lote experimental `A/B`. El ejecutor `scripts/run_v03.py` es un comando explícito separado que por defecto opera en modo `--dry-run` (sin llamadas a la API) y exige `freeze.json` + `--execute-live` + ruta externa al archivo `cases_holdout.csv` (custodiado fuera del repositorio) para correr el experimento real. Controles activos del ejecutor:
- **Aislamiento de modo (`dry_run` vs. `live`):** cada checkpoint y resumen guarda `"mode"`; una corrida `--execute-live` rechaza reutilizar checkpoints generados en `--dry-run` (`CHECKPOINT_MODE_MISMATCH`).
- **Inmutabilidad post-freeze:** cualquier cambio en `config/project.json`, parámetros efectivos, `repeat_case_ids` o `repetitions` respecto a `freeze.json` falla explícitamente (`FREEZE_MISMATCH`).
- **Reanudación segura:** al reanudar un lote, las plantillas CSV ya completadas por `I2`/`I3` (rúbrica ciega, relevancia y fundamentación) y el mapeo `blind_id` se preservan sin sobrescribirse.
- **Marcado de simulación:** cualquier reporte o figura generada desde `--dry-run` se etiqueta visiblemente con `[SIMULACIÓN / DRY-RUN — NO VÁLIDO PARA RESULTADOS FINALES]`.

```powershell
# 1. Prueba offline de contrato/flujo sobre dev (0 llamadas a Gemini)
.\.venv\Scripts\python.exe -B -m scripts.run_v03 run --cases evaluation/cases_dev.csv --dry-run

# 2. Congelación previa a V03 (solo metadatos y SHA-256 del holdout externo; nunca copia queries)
.\.venv\Scripts\python.exe -B -m scripts.run_v03 freeze --cases "<RUTA_EXTERNA>\cases_holdout.csv" --repeat-cases "<CASE_ID_1>,<CASE_ID_2>" --output results/decisions/freeze.json

# 3. Ejecución real pareada A/B (solo tras freeze y con LLM_API_KEY en sesión; reanudable desde .local/v03_runs/)
.\.venv\Scripts\python.exe -B -m scripts.run_v03 run --cases "<RUTA_EXTERNA>\cases_holdout.csv" --freeze results/decisions/freeze.json --execute-live

# 4. Consolidación de calificaciones automáticas + ciegas (I2, I3, consensus) en evaluation/scores.csv
.\.venv\Scripts\python.exe -B -m scripts.run_v03 score --run-dir .local/v03_runs/<BATCH_ID> --output evaluation/scores.csv

# 5. Tablas comparativas por categoría y figuras en results/figures/v03/
.\.venv\Scripts\python.exe -B -m scripts.run_v03 report --scores evaluation/scores.csv --output-dir results/v03 --figures-dir results/figures/v03
```

---

## 8. Cierre de E01 y verificación cruzada en segunda máquina

Para marcar `E01` como `Done` y habilitar el Gate `Q5`, un integrante distinto al autor (`I1` o `I2`) debe clonar el `SHA` congelado en otra máquina limpia, repetir los pasos 1–4 con su propia clave Free Tier y registrar comandos y salidas redactadas (sin secretos) en [`results/qa/local_smoke.md`](../results/qa/local_smoke.md).
