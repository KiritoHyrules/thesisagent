# Run the I1 integration on public development data

Run this manually from the reviewed PR #28 checkout with the common CPython 3.12
environment and an authorized Gemini credential set in `LLM_API_KEY`. This is a
real provider call, not part of the offline suite. It reads only DEV01.

```powershell
$py = "$env:LOCALAPPDATA\Temp\opencode\thesisagent-a03-lock-check\Scripts\python.exe"
@'
from pathlib import Path
from tempfile import mkdtemp
from main import _build_client
from src.evaluation import case_to_request, load_cases
from src.pipeline import run_pipeline

case = next(row for row in load_cases("evaluation/cases_dev.csv", expected_split="dev")
            if row["case_id"] == "DEV01")
client = _build_client()
if client is None:
    raise SystemExit("An authorized LLM_API_KEY is required.")
out = Path(mkdtemp(prefix="thesisagent-dev01-"))
with client:
    request = case_to_request(case)
    request.update(months=4, budget="S/0", data_access="public open data")
    result = run_pipeline(request, config={"client": client, "results_dir": str(out)})
(out / "report.md").write_text(result["report"], encoding="utf-8")
print(result["status"], result["validation"].get("status"), result["metrics"])
print("Report:", out / "report.md", "Trace:", result["trace_path"])
'@ | & $py -B -
```

Record the exact commit, outcome, report and trace. A successful proposal must
have relevant evidence, final `PASS`, at least one grounded alternative, at
least 9 of 11 valid proposal fields including all seven blocking fields,
authorized references, and a report that passes the final integrity control.
Check that the plan fits 16 weeks and the S/0 budget. Record `PARTIAL` as such if relevant
coverage is missing; a technical failure is not live acceptance. Check the
trace for actual role outputs and remain within the A03 execution budget.

If `validation.semantic` fails, inspect its `diagnostic.reason`:
`empty_response`, `invalid_json`, `invalid_schema`, `local_exception`,
`provider_error`, or `budget_exhausted`. The diagnostic contains the phase,
stage, exception class and HTTP status when available, not the provider text.
An unavailable audit stays critical; do not interpret it as a verdict on the
proposal or rerun automatically.
