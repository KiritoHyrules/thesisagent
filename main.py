"""ThesisAgent AI — CLI adapter over the shared request contract (modular source).

Usage:
  python main.py --query "Quiero investigar IA aplicada al tráfico" \
      --months 4 --budget 0 --data-access "Dataset aún no identificado"
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from src.request_adapter import RequestValidationError, build_request
from src.run_service import PersistenceError, execute_request


def _build_client():
    api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
    if not api_key:
        return None
    from openai import OpenAI

    return OpenAI(api_key=api_key, base_url=base_url)


def _split_csv(value):
    if value is None:
        return None
    return [item.strip() for item in str(value).split(",") if item.strip()]


def build_parser():
    parser = argparse.ArgumentParser(
        description="ThesisAgent AI: propuesta preliminar de tesis con evidencia documental",
    )
    parser.add_argument("--query", required=True, help="interés de investigación en lenguaje natural")
    parser.add_argument("--career", help="área o carrera declarada")
    parser.add_argument("--skills", help="habilidades declaradas, separadas por coma")
    parser.add_argument("--months", help="meses disponibles (entero positivo)")
    parser.add_argument("--budget", help="presupuesto en PEN (número no negativo; 0 es válido)")
    parser.add_argument("--hardware", help="hardware disponible declarado")
    parser.add_argument("--data-constraints", help="restricciones de datos, separadas por coma")
    parser.add_argument("--data-access", help="declaración de acceso a datos")
    parser.add_argument("--request-id", help="identificador reproducible para la ejecución")
    return parser


def run(argv=None):
    args = build_parser().parse_args(argv)
    try:
        request = build_request(
            args.query,
            career=args.career,
            skills=_split_csv(args.skills),
            months=args.months,
            budget=float(args.budget) if args.budget is not None else None,
            hardware=args.hardware,
            data_constraints=_split_csv(args.data_constraints),
            data_access=args.data_access,
            request_id=args.request_id,
        )
    except ValueError as error:
        message = error.message if isinstance(error, RequestValidationError) else str(error)
        field = error.field if isinstance(error, RequestValidationError) else "entrada"
        print(f"Entrada inválida — {field}: {message}", file=sys.stderr)
        return 2

    client = _build_client()
    try:
        result = execute_request(request, client=client)
    except PersistenceError as error:
        print(f"No se pudo guardar la ejecución — {error}", file=sys.stderr)
        return 3
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


def main():
    raise SystemExit(run())


if __name__ == "__main__":
    main()
