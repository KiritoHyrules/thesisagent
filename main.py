"""Punto de entrada previsto — I1, M02. No es una segunda implementación."""
import argparse
import json
from src.pipeline import run_pipeline

def main():
    parser = argparse.ArgumentParser(description="ThesisAgent AI (en desarrollo)")
    parser.add_argument("--query", required=True)
    args = parser.parse_args()
    result = run_pipeline({"request_id":"CLI", "query":args.query, "career":None, "skills":[], "months":None, "data_constraints":[]})
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
