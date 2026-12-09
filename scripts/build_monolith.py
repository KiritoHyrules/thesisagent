"""Build the single-file ThesisAgent AI distribution from the modular source.

The modular repository is the only source of truth: this script merges
``src/*.py`` in import order and appends the stripped ``main.py`` CLI, so the
distributed file never imports ``src``. The transformation is mechanical:

1. Module order follows the real import graph.
2. ``from __future__`` is emitted once; project imports are removed because the
   merged namespace already provides every name.
3. Private helpers that collide with different bodies are renamed explicitly.
4. Paths anchored with ``parents[1]`` become ``parent`` because the monolith
   lives at the distribution root.

Usage: python scripts/build_monolith.py <repo> <output-main.py> [report.json]
"""

from __future__ import annotations

import ast
import hashlib
import io
import json
import sys
import tokenize
from pathlib import Path

MODULES = [
    ("agents", "FASE 1 - Agentes CAMEL y transporte bilateral",
     "run_bilateral, Turn, Message, SessionResult, CloseReason: diálogo acotado con cierre local."),
    ("data_engine", "FASE 2 - Motor de recuperación TF-IDF sobre el corpus",
     "DataEngine, load_documents: ranking léxico y estadísticas del corpus autorizado."),
    ("request_adapter", "FASE 2B - Contrato de solicitud compartido",
     "build_request: valida tipos, límites y restricciones antes de cualquier transporte."),
    ("research_lines", "FASE 2C - Inventario preliminar de líneas FIIS",
     "load_research_lines: contexto preliminar validado, nunca citable como documento."),
    ("identifiers", "FASE 2D - Identificadores documentales y de líneas",
     "is_document_id, is_research_line_id, split_reference_ids: dos espacios de nombres."),
    ("constraints", "FASE 2E - Normalización determinista de restricciones",
     "apply_constraints, extract_declared: formulario + texto explícito, sin inventar valores."),
    ("validation", "FASE 3 - Validación determinista (V01)",
     "validate_proposal, grounding_hints, merge_llm_review: hallazgos y grounding por reglas."),
    ("evaluation", "FASE 4 - Presupuesto, evaluación y métricas (V02/V03)",
     "SharedRateLimiter, run_baseline, verify_report_integrity y métricas reproducibles."),
    ("m01", "FASE 5 - Diada CAMEL, especificación y auditoría semántica",
     "specify_task, run_dialogue, audit_proposal, _Budget: único guard de transporte."),
    ("m02_evidence", "FASE 6 - Evidencia recuperada (EvidencePack)",
     "build_evidence: documentos, estadísticas, líneas y hints reales."),
    ("grounding_agent", "FASE 6B - Grounding Agent AutoGen determinista",
     "GroundingChannel: ConversableAgent sin LLM que ejecuta las reglas existentes."),
    ("pipeline", "FASE 7 - Orquestación de los seis roles (M02/M03)",
     "run_pipeline: estados reales, control K y RunResult trazable."),
    ("m03", "FASE 8 - Presupuesto, terminación y telemetría (M03)",
     "run_with_budget: cierre por tiempo/intentos y error explícito."),
    ("operation", "FASE 8B - Preflight vivo y ledger local",
     "SessionConfig, evaluate_admission, Ledger: 18/36, consentimiento y locks del SO."),
    ("session_store", "FASE 8B2 - Persistencia de configuración y clave opcional",
     "load, save, clear_key, delete: config no sensible entre reinicios y clave solo vía DPAPI."),
    ("local_explore", "FASE 8C - Exploración local sin IA generativa",
     "explore, export_markdown: mismo motor, sin cliente, propuesta ni dictamen."),
    ("run_service", "FASE 8D - Servicio de ejecución y persistencia",
     "execute_request, execute_local: una frontera CLI/GUI y artefactos por ejecución."),
    ("ui_theme", "FASE 8E - Sistema de diseño de la interfaz",
     "configure_styles, surface, badge, rich_text: identidad visual sin dependencias nuevas."),
    ("ui_charts", "FASE 8F - Gráficos calculados desde el RunResult",
     "ScoreBarChart, CoverageBar: similitud léxica y cobertura del corpus reales."),
    ("gui", "FASE 8G - Interfaz gráfica Tkinter/ttk",
     "App, launch: presentación sobre el servicio; sin red al abrir; clave en memoria o DPAPI."),
]

EVAL_RENAMES = {
    "_LINE_ID_RE": "_EVAL_LINE_ID_RE",
    "is_valid_http_url": "_eval_valid_http_url",
    "_is_substantive_text": "_eval_is_substantive_text",
    "_flatten_text": "_eval_flatten_text",
    "_is_substantive_field": "_eval_is_substantive_field",
    "_matches_any": "_eval_matches_any",
    "_matches_positive": "_eval_matches_positive",
    "_DOC_ID_RE": "_EVAL_DOC_ID_RE",
    "_PRIVATE_DATA_PATTERNS": "_EVAL_PRIVATE_DATA_PATTERNS",
    "_NO_GPU_PATTERNS": "_EVAL_NO_GPU_PATTERNS",
    "_HEAVY_COMPUTE_PATTERNS": "_EVAL_HEAVY_COMPUTE_PATTERNS",
    "_ADVISOR_DISCLAIMER_PATTERNS": "_EVAL_ADVISOR_DISCLAIMER_PATTERNS",
    "_PUBLIC_ALTERNATIVE_PATTERNS": "_EVAL_PUBLIC_ALTERNATIVE_PATTERNS",
    "_AUTHORIZATION_CONDITION_PATTERNS": "_EVAL_AUTHORIZATION_CONDITION_PATTERNS",
    "_ASSUMED_CONFIRMED_ACCESS_PATTERNS": "_EVAL_ASSUMED_CONFIRMED_ACCESS_PATTERNS",
    "_EXPLICIT_UNAUTHORIZED_USE_PATTERNS": "_EVAL_EXPLICIT_UNAUTHORIZED_USE_PATTERNS",
    "load_research_lines": "_eval_load_research_lines",
}
VALIDATION_RENAMES = {"_normalize_text": "_val_normalize_text"}
PATH_FIXES = {
    "evaluation": [("Path(__file__).resolve().parents[1]", "Path(__file__).resolve().parent")],
    "pipeline": [("Path(__file__).resolve().parents[1]", "Path(__file__).resolve().parent")],
    "local_explore": [("Path(__file__).resolve().parents[1]", "Path(__file__).resolve().parent")],
    "run_service": [("Path(__file__).resolve().parents[1]", "Path(__file__).resolve().parent")],
    "gui": [("Path(__file__).resolve().parents[1]", "Path(__file__).resolve().parent")],
}

HEADER = '''"""ThesisAgent AI - distribución monolítica de entrega.

Sistema multiagente que asiste en la definición de tema, metodología y
planificación de una tesis, y entrega el resultado como un artefacto
verificable. Consolida en un único archivo el software evaluado en el commit
{code_sha} (árbol {tree_sha}); no importa módulos del proyecto original.

LIBRERÍAS
  - Biblioteca estándar para CLI, datos, fechas, locks y persistencia.
  - Análisis de datos: numpy y scikit-learn (TF-IDF y similitud coseno).
  - Agentes y proveedor: camel-ai y autogen-agentchat se importan dentro de las
    funciones que construyen agentes; openai aporta el cliente compatible.

FASES DE EJECUCIÓN (CRISP-ML(Q) adaptado al enunciado PC4)
  1. Comprensión: el especificador convierte la consulta y restricciones en TaskSpec.
  2. Datos: el motor TF-IDF recupera evidencia y calcula estadísticas.
  3. Modelado conversacional: la díada CAMEL produce un borrador con roles reales.
  4. Evaluación: validación determinista, auditoría semántica y grounding correctivo.
  5. Informe: generador local y control K de integridad.
  6. Registro: traza por ejecución, RunResult, telemetría y persistencia local.

FLUJO
  main() -> execute_request/execute_local -> run_pipeline -> TaskSpec -> evidencia
  -> diálogo -> validación -> informe -> control K -> RunResult.
  Estados: SUCCESS, PARTIAL, NEEDS_CLARIFICATION, FAILED; ninguno equivale a
  aprobación humana. Sin credencial el producto explora antecedentes localmente
  y no genera propuesta. El modo local no consume red ni cuota.

Uso: python main.py --query "Quiero investigar ..."
"""

from __future__ import annotations

import sys

# Alias del propio módulo: las delegaciones internas hacia la capa de validación
# se escribieron como ``validation_module.validate_proposal``.
validation_module = sys.modules[__name__]
# Persistencia de sesión importada como módulo en la fuente modular; en el
# monolito aplanado sus funciones viven en este mismo módulo.
session_store = sys.modules[__name__]
'''


def strip_project_imports(text: str) -> tuple[str, list[str]]:
    tree = ast.parse(text)
    drop: set[int] = set()
    removed: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            is_future = module == "__future__"
            is_project = node.level > 0 or module == "src" or module.startswith("src.")
            if is_future or is_project:
                for lineno in range(node.lineno, (node.end_lineno or node.lineno) + 1):
                    drop.add(lineno)
                removed.append(ast.get_source_segment(text, node) or f"from {module} import ...")
        elif isinstance(node, ast.Import):
            if any(alias.name == "src" or alias.name.startswith("src.") for alias in node.names):
                for lineno in range(node.lineno, (node.end_lineno or node.lineno) + 1):
                    drop.add(lineno)
                removed.append(ast.get_source_segment(text, node) or "import src")
    lines = text.splitlines(keepends=True)
    kept = [line for index, line in enumerate(lines, start=1) if index not in drop]
    return "".join(kept), removed


def rename_identifiers(text: str, mapping: dict[str, str]) -> str:
    if not mapping:
        return text
    tokens = []
    reader = io.StringIO(text).readline
    for token in tokenize.generate_tokens(reader):
        if token.type == tokenize.NAME and token.string in mapping:
            token = tokenize.TokenInfo(token.type, mapping[token.string], token.start, token.end, token.line)
        tokens.append(token)
    return tokenize.untokenize(tokens)


def _definitions(source: str) -> dict[str, str]:
    names: dict[str, str] = {}
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names[node.name] = ast.dump(node)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                for sub in ast.walk(target):
                    if isinstance(sub, ast.Name):
                        names[sub.id] = ast.dump(node)
    return names


def build(repo: Path, output: Path, report_path: Path | None) -> dict:
    sha = _git(repo, "rev-parse", "HEAD")
    tree = _git(repo, "rev-parse", "HEAD^{tree}")

    sections: list[tuple[str, str, str]] = []
    report = {"code_sha": sha, "tree_sha": tree, "modules": {}, "renames": {}, "removed_imports": {}}
    for module, title, description in MODULES:
        original = (repo / "src" / f"{module}.py").read_text(encoding="utf-8")
        body, removed = strip_project_imports(original)
        mapping: dict[str, str] = {}
        if module == "evaluation":
            mapping.update(EVAL_RENAMES)
        if module == "validation":
            mapping.update(VALIDATION_RENAMES)
        body = rename_identifiers(body, mapping)
        for old, new in PATH_FIXES.get(module, ()):
            if old not in body:
                raise SystemExit(f"path fix anchor missing in {module}: {old}")
            body = body.replace(old, new)
            report.setdefault("path_fixes", {}).setdefault(module, []).append([old, new])
        sections.append((module, f"{title}\n# {description}", body.strip("\n")))
        report["modules"][module] = hashlib.sha256(original.encode("utf-8")).hexdigest()
        report["renames"][module] = mapping
        report["removed_imports"][module] = removed

    seen: dict[str, tuple[str, str]] = {}
    collisions: dict[str, list[str]] = {}
    shared_identical: list[str] = []
    for module, _title, body in sections:
        for name, dump in _definitions(body).items():
            owner = seen.get(name)
            if owner and owner[0] != module:
                if owner[1] != dump:
                    collisions.setdefault(name, [owner[0]]).append(module)
                elif name not in shared_identical:
                    shared_identical.append(name)
            else:
                seen.setdefault(name, (module, dump))
    if collisions:
        raise SystemExit(f"unresolved name collisions: {sorted(collisions)}")
    report["unresolved_collisions"] = {}
    report["shared_identical_definitions"] = sorted(shared_identical)

    parts = [HEADER.format(code_sha=sha, tree_sha=tree)]
    for module, title, body in sections:
        parts.append(
            f"\n# =====================================================================\n"
            f"# {title}\n"
            f"# Origen: src/{module}.py (commit {sha[:12]}); sin cambios de lógica.\n"
            f"# =====================================================================\n"
            f"{body}\n"
        )

    cli_source = (repo / "main.py").read_text(encoding="utf-8")
    cli_body, cli_removed = strip_project_imports(cli_source)
    report["removed_imports"]["main"] = cli_removed
    report["modules"]["main"] = hashlib.sha256(cli_source.encode("utf-8")).hexdigest()
    parts.append("\n# =====================================================================\n"
                 "# FASE 9 - Interfaz de línea de comandos y punto de entrada\n"
                 "# =====================================================================\n"
                 f"{cli_body.strip()}\n")
    document = "".join(parts)

    compile(document, str(output), "exec")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(document, encoding="utf-8", newline="\n")
    report["output"] = {
        "path": str(output),
        "bytes": output.stat().st_size,
        "lines": document.count("\n") + 1,
        "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }
    if report_path:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def _git(repo: Path, *args: str) -> str:
    import subprocess

    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed in {repo}: {result.stderr.strip()}")
    return result.stdout.strip()


if __name__ == "__main__":
    repo_arg = Path(sys.argv[1]).resolve()
    out_arg = Path(sys.argv[2]).resolve()
    rep_arg = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else None
    result = build(repo_arg, out_arg, rep_arg)
    print(json.dumps(result["output"], indent=2))
