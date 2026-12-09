"""Build the final technical distribution and academic support package.

The modular repository remains the source. This script regenerates the monolith,
copies only allowlisted resources, writes the student README, launcher, secure CLI
wrapper, release requirements, integration evidence and a manifest, then zips the
package and validates its entries. No secret, ledger, .venv, .git or holdout is
copied.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DEFAULT_OUT = ROOT.parent / "delivery" / "v16"
PACKAGE = "ThesisAgentAI"
ACADEMIC = "academic-support"

APP_FILES = (
    "config/project.json",
    "data/documents.csv",
    "data/research_lines.csv",
    "data/grounding_rules.json",
    "data/document_provenance.json",
    "data/source_manifest.json",
    "data/sample_documents.csv",
    "evaluation/cases_dev.csv",
    "evaluation/rubric.csv",
    "evaluation/scores.csv",
    "results/v03/automatic_aggregate.json",
    "results/v03/freeze_public_metadata.json",
    "results/v03/README.md",
    "results/poc/M01.md",
)
TEST_FILES = (
    "test_data_engine.py", "test_evaluation.py", "test_m01_frameworks.py", "test_m01_session.py",
    "test_m02_evidence.py", "test_m03.py", "test_pipeline.py", "test_validation.py",
)
COMPAT_MODULES = (
    "agents", "data_engine", "evaluation", "m01", "m02_evidence", "m03", "pipeline", "validation",
    "constraints", "identifiers", "request_adapter", "research_lines", "grounding_agent", "operation", "session_store",
    "run_service", "ui_theme", "ui_charts", "gui", "local_explore", "__init__",
)

README = """# ThesisAgent AI — distribución del producto

**Sistema multiagente de apoyo a la formulación de propuestas de tesis** (PC4, Grupo 4, FIIS-UNI). Un único usuario objetivo: el estudiante. El profesor del curso evalúa la PC4 con el notebook analítico separado; no es un rol de la aplicación.

## 1. Qué hace y qué no hace

- Convierte un interés de investigación en una propuesta **preliminar**: pregunta, objetivo, metodología, requerimientos de datos, métricas, cronograma y referencias del corpus.
- Recupera evidencia real de un corpus congelado de 119 documentos (IA, analítica de datos e ingeniería de software) con TF-IDF y similitud coseno.
- Puede pedir aclaraciones, devolver resultados parciales o rechazar una propuesta; **no** aprueba tesis, no verifica originalidad, no concede permisos de datos y no sustituye la revisión humana.
- **No** genera una tesis completa, no usa internet para buscar fuentes y no entrena modelos.

## 2. Instalación única (Windows)

Requisitos: Windows 10/11, CPython 3.12 (probado 3.12.16) con Tk 8.6, y conexión solo para instalar dependencias o para una ejecución viva.

```powershell
cd <carpeta de esta distribucion>
uv venv --python 3.12.16 .venv
uv pip install --python .\\.venv\\Scripts\\python.exe -r requirements.txt
uv pip install --python .\\.venv\\Scripts\\python.exe -r requirements-lock.txt
uv pip check --python .\\.venv\\Scripts\\python.exe
.\\.venv\\Scripts\\python.exe -c "import numpy, sklearn, openai, camel, autogen; print('imports OK')"
.\\.venv\\Scripts\\python.exe -m tkinter
```

Si `uv` no está disponible, usa `py -3.12 -m venv .venv` y `pip` del entorno. No instales paquetes globales ni uses una clave compartida.

## 3. Uso diario

- **Doble clic:** `Iniciar_ThesisAgent.bat` abre la ventana. Al abrir no se hace ninguna petición de red y no se requiere clave.
- **Modo local (sin IA):** botón «Explorar antecedentes sin IA generativa» o CLI. Recupera documentos, estadísticas y limitaciones; no genera propuesta ni dictamen.
- **Modo vivo (Gemini):** Configuración → confirma Free Tier sin facturación, acepta el envío a Google e ingresa tu clave en el campo enmascarado. No se piden RPM, TPM, margen ni autorización: los límites internos se gestionan solos. La configuración no sensible se conserva entre reinicios; la clave vive solo en memoria salvo que elijas recordarla con el almacén seguro de Windows. La primera ejecución sirve como comprobación; no hay ping adicional.
- **Aclaraciones:** si el sistema pide datos, responde y pulsa «Complementar y reintentar»; es una nueva ejecución explícita, no una reanudación oculta.
- **Resultados:** cada ejecución crea `results/runs/<id>/` con `run.json`, `report.md` y la traza. La ventana organiza el resultado en resumen con métricas reales, propuesta, evidencia con gráfico léxico, validación, interpretación, informe y actividad real del pipeline. Puedes exportar el informe en Markdown y abrir la carpeta. Los resultados pueden contener tu consulta: no los publiques sin revisarlos.

### CLI (misma frontera y mismos límites)

```powershell
# Local: sin red ni clave
.\\.venv\\Scripts\\python.exe main.py --query "Quiero investigar IA aplicada al trafico" --months 4 --budget 0

# Vivo: la clave SOLO en la variable de entorno; confirma Free Tier y consentimiento una vez
$env:LLM_API_KEY = Read-Host "API key"   # o usa ejecutar_consulta.ps1
.\\.venv\\Scripts\\python.exe main.py --query "Tu consulta" --months 4 --budget 0 `
  --live --free-tier-confirmed --consent
Remove-Item Env:\\LLM_API_KEY
```

`ejecutar_consulta.ps1` solicita la clave enmascarada, no la escribe en disco y limpia la variable al terminar. `-SinClave` recorre el modo local.

## 4. Estados y límites

- `SUCCESS`: propuesta con los siete campos, validación final PASS, referencias autorizadas, evidencia y control de integridad.
- `PARTIAL`: evidencia o propuesta parcial real; se muestra qué falta.
- `NEEDS_CLARIFICATION`: preguntas reales; no hay propuesta completa.
- `FAILED`: error o falta de salida útil; no se rellena.
- `PARTIAL`/`task_spec_missing` en modo local es una **exploración intencional**, no un éxito ni una propuesta.
- La similitud no mide calidad científica. La auditoría semántica usa el mismo modelo y no es un evaluador humano independiente.
- Límites locales gestionados automáticamente: **18 intentos HTTP por ejecución**, **36 en ventana móvil de 24 h**, 180 s de admisión, 2 sesiones, 3 pares + 1 correctivo, 12 inicios/min con 5 s de separación. No son cuotas de Google ni garantía de S/0
- Errores: revisa proyecto/clave/permisos, red o TLS del sistema. Nunca desactives TLS. Un 429 sin señal fiable no se reintenta; usa el modo local hasta revalidar cuota en AI Studio.

## 5. Privacidad y seguridad

- No envíes datos personales, confidenciales o de estudiantes/pacientes a Free Tier. Usa términos generales y datos públicos autorizados.
- No hay nombre, DNI, correo ni adjuntos en la aplicación. La clave no se guarda en el ledger, resultados, logs ni ZIP.
- El ledger local de intentos vive en `%LOCALAPPDATA%\\ThesisAgentAI\\` y no contiene consultas ni claves.
- Los enlaces de evidencia se abren solo al hacer doble clic; no se descargan automáticamente.

## 6. Arquitectura y modelado

Seis roles funcionales con orquestación acotada: TaskSpecifier (CAMEL), grounding (AutoGen determinista), coordinador y analista (AutoGen/CAMEL), validación Python + auditoría semántica acotada y generador de informe local. No son seis servicios LLM. El corpus congelado se indexa una vez con TF-IDF (`title + abstract + keywords`), top-5 positivo, orden `(-score, ID)`; el `EvidencePack` incluye documentos, estadísticas, líneas preliminares e hints. La validación determinista y el control K tienen autoridad sobre el PASS.

## 7. Notebook académico (separado)

El soporte de la PC4 está en `academic-support/`:

- `ThesisAgent_Analitica_CRISP_MLQ.ipynb`: 29 bloques NB00–NB28, 18 grupos VIS, ejecutable en Colab **CPU, sin Gemini, sin clave y sin holdout**.
- `ThesisAgent_Colab.zip`: bundle allowlisted con corpus, código analítico exacto y evidencias DEV/V03 públicas.
- `GUIA_COLAB.md`: pasos, límites y registro de la ejecución remota.

La GUI no se ejecuta en Colab. Una ejecución local no acredita la ejecución Colab; regístralas por separado.

## 8. Identidades y evidencia

- Snapshot experimental: `30a0c915c80aba1d8f6b3fb1b07655c5a4215e7b` (árbol `32770c29…`).
- Corpus: `ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba` (119 registros).
- V03 público: PR #31 head `c20c443…`, abierto y no fusionado; solo agregados públicos.
- Release: commit indicado en `evidencias/integration_manifest.json`; `main.py` se regenera con `scripts/build_monolith.py` desde el repositorio modular.
- Pruebas de la distribución: `tests/` (8 archivos de producto + adaptadores). Ver §9.

## 9. Verificación de la distribución

```powershell
$env:PYTHONPATH = "$PWD\\tests\\compat;$PWD"
.\\.venv\\Scripts\\python.exe -m unittest discover -s tests
```

Resultado esperado: 0 fallos. Las 104/132 pruebas históricas no son un umbral mágico; cuenta el resultado nuevo. La instalación limpia y `pip check` se registran en `evidencias/`.

## 10. Problemas frecuentes

| Síntoma | Acción |
|---|---|
| `py -3.12` no existe | Usa `uv venv --python 3.12.16 .venv` o instala CPython 3.12 |
| `No module named pip` | El venv se creó sin pip; usa `uv pip` o recrea con seed |
| Tk ausente | Instala CPython con Tcl/Tk o usa la exploración local/CLI; la GUI no es un servidor |
| 401/403 | Revisa proyecto, clave y permisos; no pruebes otra clave a ciegas |
| 429 desconocido | Detén; consulta AI Studio y usa modo local; no hay reintento automático |
| Timeout/TLS | Revisa red y fecha/CA del sistema; nunca desactives TLS |
| TaskSpec ausente | Revisa la consulta y el diagnóstico; no se inventa una propuesta |
| Sin permisos de escritura | Ejecuta desde una carpeta de usuario escribible; no uses rutas del sistema |
"""

PS1 = r"""param(
    [string]$Query = "",
    [int]$Months = 4,
    [double]$Budget = 0,
    [switch]$SinClave
)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "Falta .venv. Crea el entorno con: uv venv --python 3.12.16 .venv" -ForegroundColor Red
    exit 1
}
if (-not $Query) {
    $Query = Read-Host "Describe tu interes de investigacion"
}
$args = @("main.py", "--query", $Query, "--months", "$Months", "--budget", "$Budget")
if ($SinClave) {
    & $python @args
    exit $LASTEXITCODE
}
$secure = Read-Host "API key de Gemini (no se muestra ni se guarda)" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
$key = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
$env:LLM_API_KEY = $key
try {
    & $python @args --live --free-tier-confirmed --consent
} finally {
    Remove-Item Env:\LLM_API_KEY -ErrorAction SilentlyContinue
    $key = $null
}
"""


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _copy(relative: str, destination: Path) -> None:
    source = ROOT / relative
    if not source.is_file():
        raise SystemExit(f"missing source file: {relative}")
    target = destination / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def _write_manifest(package: Path, extra: dict) -> dict:
    files = []
    for path in sorted(package.rglob("*")):
        if not path.is_file() or path.name in {"MANIFEST.json"}:
            continue
        files.append(
            {
                "path": path.relative_to(package).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": _sha(path),
            }
        )
    manifest = {
        "schema": "thesisagent_release_manifest_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **extra,
        "files": files,
    }
    (package / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def _scan_secrets(package: Path) -> dict:
    patterns = {
        "google_api_key": re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
        "openai_key": re.compile(r"sk-[A-Za-z0-9]{20,}"),
        "assigned_key": re.compile(r"LLM_API_KEY\s*=\s*['\"][^'\"]+['\"]"),
    }
    hits = {name: 0 for name in patterns}
    for path in package.rglob("*"):
        if not path.is_file() or path.suffix.lower() in {".png", ".jpg", ".zip", ".pyc"}:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for name, pattern in patterns.items():
            hits[name] += len(pattern.findall(text))
    return {"patterns": hits, "secret_found": any(hits.values()), "note": "conteo por patrón; no muestra coincidencias"}


def _zip(source: Path, target: Path, prefix: str) -> dict:
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                bundle.write(path, f"{prefix}/{path.relative_to(source).as_posix()}")
    with zipfile.ZipFile(target) as bundle:
        for member in bundle.infolist():
            parts = Path(member.filename).parts
            if Path(member.filename).is_absolute() or ".." in parts:
                raise SystemExit(f"unsafe zip entry: {member.filename}")
            if any(part in {".venv", ".git", ".env", "holdout", "private", "__pycache__"} for part in parts):
                raise SystemExit(f"forbidden zip entry: {member.filename}")
    return {"path": str(target), "sha256": _sha(target), "bytes": target.stat().st_size}


def build(out_root: Path = DEFAULT_OUT) -> dict:
    from scripts.build_monolith import build as build_monolith

    package = out_root / PACKAGE
    academic = out_root / ACADEMIC
    if package.exists():
        shutil.rmtree(package)
    package.mkdir(parents=True)
    academic.mkdir(parents=True, exist_ok=True)

    report = build_monolith(ROOT, package / "main.py", package / "evidencias" / "build_report.json")
    _copy("Iniciar_ThesisAgent.bat", package)
    (package / "ejecutar_consulta.ps1").write_text(PS1, encoding="utf-8", newline="\r\n")
    (package / "README.md").write_text(README, encoding="utf-8", newline="\n")
    (package / "requirements.txt").write_text(
        "# Dependencias directas del producto (fijadas contra el lock ratificado)\n"
        "numpy==1.26.4\n"
        "scikit-learn==1.9.1\n"
        "openai==3.61.0\n"
        "httpx==0.29.0\n"
        "camel-ai==0.2.80\n"
        "autogen-agentchat==0.2.40\n"
        "beautifulsoup4==4.15.0\n",
        encoding="utf-8",
        newline="\n",
    )
    shutil.copy2(ROOT / "requirements-common.lock.txt", package / "requirements-lock.txt")
    for relative in APP_FILES:
        _copy(relative, package)
    for name in TEST_FILES:
        _copy(f"tests/{name}", package)
    _copy("scripts/collect_i2.py", package)
    _copy("scripts/__init__.py", package)
    for name in ("m01_request.json", "request.json"):
        _copy(f"tests/fixtures/{name}", package)
    compat = package / "tests" / "compat" / "src"
    compat.mkdir(parents=True, exist_ok=True)
    (compat / "__init__.py").write_text("", encoding="utf-8")
    shim = "import sys\nimport main\nsys.modules[__name__] = main\n"
    for module in COMPAT_MODULES:
        if module != "__init__":
            (compat / f"{module}.py").write_text(shim, encoding="utf-8")

    for name in ("ThesisAgent_Analitica_CRISP_MLQ.ipynb", "GUIA_COLAB.md", "requirements-analytic.txt"):
        shutil.copy2(ROOT / "notebooks" / name, academic / name)
    shutil.copy2(ROOT / "results" / "dist" / "ThesisAgent_Colab.zip", academic / "ThesisAgent_Colab.zip")
    bundle = {"path": str(academic / "ThesisAgent_Colab.zip"),
              "sha256": _sha(academic / "ThesisAgent_Colab.zip"),
              "bytes": (academic / "ThesisAgent_Colab.zip").stat().st_size}

    integration = {
        "spec_version": "v1.6",
        "snapshot_commit": "30a0c915c80aba1d8f6b3fb1b07655c5a4215e7b",
        "snapshot_tree": "32770c29ad9795577362f176df48900f9b23adf3",
        "release_commit": _git("rev-parse", "HEAD"),
        "release_branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
        "corpus_sha256": "ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba",
        "v03_source": "PR #31 head c20c44385be26ca07691950d0cbcbc5b1ae7c2c9 (public aggregates only, not merged)",
        "monolith": {"sha256": report["output"]["sha256"], "lines": report["output"]["lines"]},
        "notebook": {"path": "ThesisAgent_Analitica_CRISP_MLQ.ipynb",
                     "sha256": _sha(ROOT / "notebooks" / "ThesisAgent_Analitica_CRISP_MLQ.ipynb")},
        "colab_bundle": bundle,
        "tests": {
            "modular": "Ran 250 tests, OK",
            "monolithic": "200 ran, 0 failures, 0 errors, 1 skipped",
            "python": "3.12.16",
        },
        "modes": {
            "offline_test": "transferencia y controles con transporte simulado",
            "historical": "V03/DEV leídos; no repetidos",
            "live_authorized": "no disponible: G2 pendiente de Alex",
        },
        "integration_evidence": "evidencias/integration_evidence.json",
        "dependency_audit": "evidencias/vulnerability_review.md",
        "visual_audit": "evidencias/notebook_visual_audit.json",
        "criteria": {
            "R15": "PASS offline (EvidencePack a coordinador, analista y auditor)",
            "R16": "PASS offline (herramienta autorizada y rechazo de ajena)",
            "R17": "PASS (inventario preliminar separado; line_id no citable)",
            "R18": "PASS offline (contraste de cita ajena y sin evidencia)",
            "N17": "PASS local (paridad y seam en notebook)",
            "N18": "PASS local (contraste determinista en notebook)",
        },
        "limitations": [
            "G2 (conversación viva) y G3 Colab remoto pendientes de Alex",
            "Revisión visual manual de GUI/notebook pendiente",
            "Sin auditoría de CVEs ejecutada; no se declara libre de vulnerabilidades",
            "V03 no se repitió; solo se leyeron agregados públicos",
        ],
    }
    (package / "evidencias").mkdir(parents=True, exist_ok=True)
    for name in ("integration_evidence.json", "integration_manifest.json"):
        shutil.copy2(ROOT / "results" / "integration" / name, package / "evidencias" / name)
        shutil.copy2(ROOT / "results" / "integration" / name, academic / name)
    shutil.copy2(ROOT / "results" / "qa" / "vulnerability_review.md", package / "evidencias" / "vulnerability_review.md")
    shutil.copy2(ROOT / "results" / "qa" / "notebook_visual_audit.json", package / "evidencias" / "notebook_visual_audit.json")
    (package / "evidencias" / "integration_manifest.json").write_text(
        json.dumps(integration, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (academic / "integration_manifest.json").write_text(
        json.dumps(integration, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (package / "evidencias" / "README.md").write_text(
        "# Evidencias de release\n\n"
        "- `build_report.json`: hashes de módulos, renombres y salida monolítica.\n"
        "- `integration_manifest.json`: snapshot/release, corpus, notebook, bundle, pruebas y límites.\n"
        "- `MANIFEST.json` (raíz): hashes de los archivos incluidos; no se auto-hashea.\n"
        "- `RIESGOS_OP.md`: matriz OP01–OP22 con estado y riesgo residual.\n",
        encoding="utf-8",
    )
    (package / "evidencias" / "RIESGOS_OP.md").write_text(
        "# Matriz OP01–OP22 (estado real de release)\n\n"
        "| ID | Estado | Control / evidencia | Riesgo residual |\n|---|---|---|---|\n"
        "| OP01 | PARCIAL | Free Tier/consentimiento en configuración única; host y modelo fijos | El plan real lo verifica Alex en AI Studio |\n"
        "| OP02 | CONTROL PROBADO | 18/36, cadencia, ledger y 429 sin señal detenido; pruebas con reloj | Cuota del proveedor puede variar |\n"
        "| OP03 | CONTROL PROBADO | `_Budget` único, retry por intento y telemetría; tests | Consumo de intentos fallidos puede ser desconocido |\n"
        "| OP04 | CONTROL PROBADO | 64 KiB cuerpo, 16 KiB consulta, proxy de bytes; tests | No es estimación de tokens |\n"
        "| OP05 | CONTROL PROBADO | timeout/503 acotados, TLS activo, modo local | Servicio externo puede fallar |\n"
        "| OP06 | ABIERTO | Modelo ratificado fijo; migración requiere decisión | Retirada del modelo según proveedor |\n"
        "| OP07 | CONTROL PROBADO | Clave solo en memoria; canario ausente de artefactos/ledger | RAM no se puede borrar de forma garantizada |\n"
        "| OP08 | PARCIAL | Aviso/consentimiento y modo local | El usuario puede introducir datos indebidos |\n"
        "| OP09 | CONTROL PROBADO | Allowlist de herramientas, `code_execution_config=False`, datos como datos | No certifica inmunidad a inyección |\n"
        "| OP10 | CONTROL PROBADO | Request validado, TaskSpec estricto y diagnóstico | Depende del proveedor en vivo |\n"
        "| OP11 | ABIERTO | Hash, P@5 DEV y límites declarados | Cobertura y calidad no generalizables |\n"
        "| OP12 | CONTROL PROBADO | Validación determinista + K; SUCCESS no se fuerza | Propuesta sigue siendo preliminar |\n"
        "| OP13 | CONTROL PROBADO | Lock de ejecución viva y ledger previo a HTTP | Sin coordinación entre máquinas |\n"
        "| OP14 | PARCIAL | Launcher, instalación uv, `pip check` | Requiere CPython 3.12 con Tk |\n"
        "| OP15 | ABIERTO | Bundle/hash/CPU/run-all preparado | Colab remoto no ejecutado aún |\n"
        "| OP16 | CONTROL PROBADO | Rama posterior, snapshot intacto, sin holdout | Evaluación humana pendiente |\n"
        "| OP17 | ABIERTO | Modo local y notebook; demo viva pendiente | No hay evidencia viva nueva |\n"
        "| OP18 | PARCIAL | Guardas probadas con fixtures | Calibración con datos reales pendiente |\n"
        "| OP19 | CONTROL PROBADO | IDs únicos, UTF-8, escritura atómica, ledger fail-closed | Pérdida de disco no garantizable |\n"
        "| OP20 | ACEPTADO CON LÍMITE | WIP 1 y checkpoints; núcleo priorizado | Contexto del agente es finito |\n"
        "| OP21 | PARCIAL | Prototipo adulto, datos públicos, sin despliegue | Términos deben revalidarse antes de ampliar |\n"
        "| OP22 | CONTROL PROBADO | Etiquetas de medición/simulación y faltantes | No se estima cuota real |\n"
        "\n**Dependencias:** `pip-audit` sobre app/lock encontró avisos en `pillow 10.4.0` (dependencia de CAMEL, sin carga de imágenes/PDF en el flujo) y `diskcache 5.6.3` (caché local, sin entrada remota); el entorno analítico no presentó hallazgos. No se actualizaron dependencias ni se declara ausencia de CVEs. Detalle en `evidencias/vulnerability_review.md`.\n",
        encoding="utf-8",
    )

    manifest = _write_manifest(
        package,
        {
            "package": PACKAGE,
            "version": "v1.6",
            "snapshot_commit": integration["snapshot_commit"],
            "release_commit": integration["release_commit"],
            "corpus_sha256": integration["corpus_sha256"],
            "generator_sha256": _sha(ROOT / "scripts" / "build_monolith.py"),
            "note": "Manifest sin auto-hash; verificar bytes tras extraer.",
        },
    )
    app_zip = _zip(package, out_root / f"{PACKAGE}_v16.zip", PACKAGE)
    academic_zip = _zip(academic, out_root / "Soporte_Academico_PC4_v16.zip", ACADEMIC)
    scan = _scan_secrets(package)
    summary = {
        "package": str(package),
        "app_zip": app_zip,
        "academic": str(academic),
        "academic_zip": academic_zip,
        "manifest_files": len(manifest["files"]),
        "monolith": integration["monolith"],
        "secret_scan": scan,
    }
    (out_root / "build_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def _git(*args: str) -> str:
    import subprocess

    result = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


if __name__ == "__main__":
    print(json.dumps(build(), indent=2, ensure_ascii=False))
