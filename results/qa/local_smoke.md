# Evidencia de smoke test local cruzado — E01 / Gate Q5

> **Estado:** `PENDING` *(plantilla preparada en `i3/e01-v03-prep`; completar únicamente después de clonar el commit `SHA` congelado tras `M03` en una segunda máquina limpia. No pegar claves API, tokens ni queries de `cases_holdout.csv`)*.

---

## 1. Metadatos de la verificación

| Campo | Valor |
|---|---|
| Tarjeta / Gate | `E01` / `Q5` |
| Commit `SHA` verificado | `PENDING_FREEZE_M03_SHA` |
| Rama / tag clonado | `PENDING` |
| Fecha y hora (UTC) | `PENDING` |
| Verificador (distinto al autor de E01: `I1` o `I2`) | `PENDING` |
| Sistema operativo | `PENDING` |
| Versión exacta de Python | `PENDING` (esperado: CPython `3.12.x`) |
| Directorio de clon limpio | `PENDING` (ruta local, sin secretos) |

---

## 2. Instalación y verificación offline del entorno

Comandos ejecutados:

```powershell
# Completar con el comando exacto usado en la segunda máquina
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-common.lock.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Resultados observados:
- `pip check`: `PENDING` *(esperado: `No broken requirements found.`)*
- `unittest`: `PENDING` *(registrar número total de tests ejecutados y resultado)*
- Imports (`autogen`, `camel.agents.ChatAgent`, `mcp`, `openai`, `sklearn`, `pandas`, `matplotlib`): `PENDING`

---

## 3. Verificación EDA reproducible (D03)

Comando ejecutado (en carpeta temporal para conservar el árbol Git limpio):

```powershell
.\.venv\Scripts\python.exe -B -c "from pathlib import Path; import sys; from scripts import analyze_i2 as a; p = Path('data/documents.csv').resolve(); a.ROOT = Path('.local/smoke_eda').resolve(); sys.argv = ['analyze_i2', '--corpus', str(p)]; a.main()"
```

Resultados observados:
- Documentos reportados: `PENDING` *(esperado: `119`)*
- `corpus_version` (SHA-256): `PENDING` *(esperado: `ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba`)*
- Figuras generadas (`years.png`, `topics.png`, `types.png`, `missing.png`): `PENDING`

---

## 4. Reproducción de consulta CLI (`main.py`) con clave propia

- **Tipo de consulta probada:** `PENDING` *(normal / fuera de corpus / restricciones; usar solo consulta sintética de demo, nunca `holdout`)*
- **Proveedor / modelo efectivo:** `PENDING` *(esperado: Gemini Free Tier / `gemini-3.1-flash-lite`)*
- **Estado final (`RunResult.status`):** `PENDING`
- **Estado de validación (`ValidationResult.status`):** `PENDING`
- **Llamadas LLM / latencia (`elapsed_s`):** `PENDING`
- **Archivo `trace.jsonl` generado y revisado:** `PENDING`
- **Aviso preliminar / revisión de asesor visible (R16):** `PENDING`

Salida resumida y redactada (sin `LLM_API_KEY` ni datos sensibles):

```text
PENDING
```

*(Si la API falló durante la prueba cruzada, registrar aquí el error exacto redactado, confirmar que `RunResult` devolvió estado explícito `PARTIAL`/`FAILED` y documentar la comprobación de contingencia sobre evidencia real grabada).*

---

## 5. Lista de verificación de seguridad y reproducibilidad (`Q5`)

- [ ] No se requirieron archivos privados del autor ni rutas absolutas externas al repo.
- [ ] `git status --short` se mantiene limpio tras la prueba (sin `.env`, sin `.local/` rastreado, sin `cases_holdout.csv`).
- [ ] Ninguna clave API o cabecera `Authorization` aparece en consola guardada, JSON de salida ni `trace.jsonl`.
- [ ] El lote experimental `V03` no se ejecutó automáticamente al correr `main.py`.
- [ ] Las figuras locales (`results/figures/i2/*.png`) y trazas (`trace.jsonl`) se abren correctamente en VS Code / visor local.

---

## 6. Decisión de revisión (`E01` / `Q5`)

- **Riesgo residual estimado (`R02`, `R10`, `R16`):** `PENDING`
- **Decisión del revisor (`PASS` / `CHANGES_REQUESTED` / `BLOCKED`):** `PENDING`
- **Observaciones:** `PENDING`
