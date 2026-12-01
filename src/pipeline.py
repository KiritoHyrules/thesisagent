"""I1 — M02/M03: orquestación global."""


def run_m01(request: dict, evidence: dict, *, config: dict, client, min_pairs: int = 1) -> dict:
    """Run the walking skeleton without claiming an M02 RunResult."""
    from src.m01 import run

    return run(request, evidence, config=config, client=client, min_pairs=min_pairs)


def run_pipeline(request: dict, *, config: dict | None = None) -> dict:
    raise NotImplementedError("M02: implementar flujo real y RunResult")
