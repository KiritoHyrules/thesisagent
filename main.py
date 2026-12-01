"""Punto de entrada previsto — I1, M02. No es una segunda implementación."""
import argparse
import json
import os

from src.pipeline import run_pipeline


def _build_client():
    api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
    if not api_key:
        return None
    from openai import OpenAI

    return OpenAI(api_key=api_key, base_url=base_url)


def main():
    parser = argparse.ArgumentParser(description="ThesisAgent AI")
    parser.add_argument("--query", required=True)
    args = parser.parse_args()
    client = _build_client()
    result = run_pipeline(
        {"request_id": "CLI", "query": args.query, "career": None, "skills": [], "months": None, "data_constraints": []},
        config={"client": client},
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
