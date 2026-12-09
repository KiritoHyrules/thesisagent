#!/usr/bin/env python3
"""Lector de especificaciones v1.6; solo lectura de contratos explícitos. No ejecuta producto."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
ALLOWED = {"00_MANDATO.md", "02_MOTOR_CONTRATOS.md", "03_PRODUCTO_UX.md", "04_NOTEBOOK_CRISP_MLQ.md", "05_ACEPTACION_TRAZABILIDAD.md", "06_DISTRIBUCION_Y_CIERRE.md", "07_FUENTES_VERIFICADAS.md", "09_INTEGRACION_ANALITICA.md", "10_OPERACION_RIESGOS.md", "11_REVISION_SENIOR.md", "12_EJECUCION_FLASH.md", "13_MCP_DESARROLLO.md", "AGENTS_FRAGMENTO.md"}

def load():
    idx = json.loads((BASE / "indice.json").read_text(encoding="utf-8"))
    if idx.get("version") != "1.6":
        raise ValueError("versión del índice no compatible")
    return idx

def content(name):
    if name not in ALLOWED:
        raise ValueError("archivo fuera de la allowlist de contratos")
    path = ROOT / name
    if path.resolve().parent != ROOT.resolve() or path.is_symlink():
        raise ValueError("ruta no autorizada")
    return path.read_text(encoding="utf-8")

def check(idx):
    sources = {}
    for name, expected in idx["source_sha256_lf"].items():
        s = content(name)
        if hashlib.sha256(s.encode("utf-8")).hexdigest() != expected:
            raise ValueError(f"Contrato modificado: {name}. Reconciliar revisión autorizada o leer manualmente; no regenerar hash para ocultar cambios.")
        sources[name] = s.splitlines()
    exact = re.findall(r"^\|\s*([RUNDO]\d{2})\s*\|", content("05_ACEPTACION_TRAZABILIDAD.md"), re.M)
    mapped = set()
    seen = set()
    nbvis = set()
    for t in idx["steps"]:
        if not isinstance(t.get("mcp"), str) or not t["mcp"].strip(): raise ValueError("ruta MCP ausente")
        if t["id"] in seen: raise ValueError("microtarea duplicada")
        seen.add(t["id"])
        literal = set()
        for part in t["parts"]:
            size = 0
            for name, a, b in part:
                lines = sources[name]
                if not (1 <= a <= b <= len(lines)): raise ValueError(f"rango inválido: {name}:{a}-{b}")
                chunk = "\n".join(lines[a-1:b])
                size += len(chunk.encode("utf-8")) + 100
                if name.startswith("05"):
                    literal.update(re.findall(r"^\|\s*([RUNDO]\d{2})\s*\|", chunk, re.M))
                if name.startswith("04"):
                    nbvis.update(re.findall(r"^\|\s*((?:NB|VIS)\d{2})\b", chunk, re.M))
            if size > 16000: raise ValueError("parte demasiado grande")
        if not set(t["ids"]) <= literal: raise ValueError(f"criterios sin fila literal: {t['id']}")
        mapped.update(t["ids"])
    if len(exact)!=69 or len(set(exact))!=69 or set(exact)!=mapped or exact!=idx["criteria"]:
        raise ValueError("cobertura de criterios incorrecta")
    expected_nbvis = {f"NB{i:02}" for i in range(29)} | {f"VIS{i:02}" for i in range(1,19)}
    if not expected_nbvis <= nbvis: raise ValueError(f"NB/VIS omitidos: {sorted(expected_nbvis-nbvis)}")
    if len(seen) != 28: raise ValueError("número de microtareas incorrecto")
    if {s.split('.')[0] for s in seen} != {f"CF-{i:02}" for i in range(1,9)}: raise ValueError("tarjetas incorrectas")
    return sources

def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check"); sub.add_parser("list")
    sub.add_parser("show").add_argument("id")
    q = sub.add_parser("part"); q.add_argument("id"); q.add_argument("number", type=int)
    a = p.parse_args()
    try:
        idx = load()
        sources = check(idx)
        if a.cmd == "check":
            print(f"OK documental: {len(idx['steps'])} microtareas, 8 CF, 69 criterios, NB00–28, VIS01–18. No acredita implementación.")
            return 0
        if a.cmd == "list":
            for t in idx["steps"]: print(t["id"], t["title"], "|", len(t["parts"]), "partes")
            return 0
        t = next((x for x in idx["steps"] if x["id"] == a.id), None)
        if t is None: raise ValueError("ID desconocido; usar list")
        if a.cmd == "show":
            print(f"{t['id']} — {t['title']}")
            for key in ("pre", "work", "test", "out"):
                print(f"{key}: {t[key]}")
            print("MCP (condicional, guía 13):", t["mcp"])
            print("Criterios:", ", ".join(t["ids"]) or "G0")
            for i, part in enumerate(t["parts"], 1):
                print(f"Parte {i}/{len(t['parts'])}: " + "; ".join(f"{n}:{a}–{b}" for n,a,b in part))
            print("Leer cada parte antes de actuar. Registrar evidencia en 08; no omitir criterios transversales.")
            return 0
        if not 1 <= a.number <= len(t["parts"]): raise ValueError("número de parte fuera de rango")
        for n, start, end in t["parts"][a.number-1]:
            print(f"\n--- {n}:{start}–{end} ---")
            print("\n".join(sources[n][start-1:end]))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR documental: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
