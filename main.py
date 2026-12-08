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

from src.operation import AdmissionError, Ledger, OperationError
from src.request_adapter import RequestValidationError, build_request
from src.run_service import PersistenceError, execute_local, execute_request


def _build_client():
    api_key = os.getenv("LLM_API_KEY")
    if not api_key:
        return None
    from openai import OpenAI

    from src.m01 import BASE_URL

    # The host is fixed to the ratified endpoint; no user or env override.
    return OpenAI(api_key=api_key, base_url=BASE_URL)


def _split_csv(value):
    if value is None:
        return None
    return [item.strip() for item in str(value).split(",") if item.strip()]


def build_parser():
    parser = argparse.ArgumentParser(
        description="ThesisAgent AI: propuesta preliminar de tesis con evidencia documental",
    )
    parser.add_argument("--query", help="interés de investigación en lenguaje natural")
    parser.add_argument("--gui", action="store_true", help="abre la ventana del producto en lugar de la CLI")
    parser.add_argument("--career", help="área o carrera declarada")
    parser.add_argument("--skills", help="habilidades declaradas, separadas por coma")
    parser.add_argument("--months", help="meses disponibles (entero positivo)")
    parser.add_argument("--budget", help="presupuesto en PEN (número no negativo; 0 es válido)")
    parser.add_argument("--hardware", help="hardware disponible declarado")
    parser.add_argument("--data-constraints", help="restricciones de datos, separadas por coma")
    parser.add_argument("--data-access", help="declaración de acceso a datos")
    parser.add_argument("--request-id", help="identificador reproducible para la ejecución")
    live = parser.add_argument_group("sesión viva (Gemini Free Tier; sin clave en argumentos)")
    live.add_argument("--live", action="store_true", help="habilita una ejecución real tras el preflight")
    live.add_argument("--free-tier-confirmed", action="store_true", help="confirmaste plan Free Tier sin facturación")
    live.add_argument("--consent", action="store_true", help="aceptas enviar la consulta a Google")
    live.add_argument("--margin", help="margen diario conservador R verificado en AI Studio")
    live.add_argument("--rpm", help="RPM efectivo declarado")
    live.add_argument("--tpm", help="TPM efectivo declarado")
    live.add_argument("--authorize", help="nuevos intentos autorizados para esta sesión (máximo 18)")
    live.add_argument("--ledger", help="ruta del ledger local de intentos")
    return parser


def _build_live_session(args):
    from src.operation import SessionConfig

    missing = [
        flag
        for flag, value in (
            ("--free-tier-confirmed", args.free_tier_confirmed),
            ("--consent", args.consent),
            ("--margin", args.margin),
            ("--rpm", args.rpm),
            ("--tpm", args.tpm),
            ("--authorize", args.authorize),
        )
        if not value and value is not False
    ]
    if missing:
        raise ValueError(f"faltan datos del preflight: {', '.join(missing)}")
    return SessionConfig.create(
        model=os.getenv("THESISAGENT_MODEL", "gemini-3.1-flash-lite"),
        rpm=int(args.rpm),
        tpm=int(args.tpm),
        daily_margin=int(args.margin),
        authorized_attempts=int(args.authorize),
        free_tier_confirmed=args.free_tier_confirmed,
        consent_accepted=args.consent,
    )


def run_cli(argv=None):
    args = build_parser().parse_args(argv)
    if args.gui:
        from src.gui import launch

        return launch()
    if not args.query:
        build_parser().print_usage(sys.stderr)
        print("Falta --query (o usa --gui para la ventana).", file=sys.stderr)
        return 2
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

    live_session = None
    client = None
    if args.live:
        try:
            live_session = _build_live_session(args)
        except (ValueError, OperationError) as error:
            print(f"Sesión viva no habilitada — {error}", file=sys.stderr)
            return 4
        client = _build_client()
        if client is None:
            print("Sesión viva no habilitada — falta LLM_API_KEY en el entorno", file=sys.stderr)
            return 4
    elif os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY"):
        print("Aviso: hay una clave configurada, pero la sesión viva no se habilitó; se ejecuta en modo local.", file=sys.stderr)

    ledger = Ledger(args.ledger) if args.ledger else None
    try:
        if live_session is None:
            result = execute_local(request)
        else:
            result = execute_request(
                request,
                client=client,
                live_session=live_session,
                ledger=ledger,
            )
    except AdmissionError as error:
        print(f"Ejecución viva bloqueada — {error}", file=sys.stderr)
        return 4
    except PersistenceError as error:
        print(f"No se pudo guardar la ejecución — {error}", file=sys.stderr)
        return 3
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


def main():
    raise SystemExit(run_cli())


if __name__ == "__main__":
    main()
