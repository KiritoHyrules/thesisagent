import unittest
from unittest.mock import patch

from src.m03 import run_with_budget


class M03Tests(unittest.TestCase):
    @patch("src.m03.run_pipeline")
    def test_success_propagates_telemetry(self, mock_run):
        mock_run.return_value = {"run_id": "R1", "request_id": "R1", "status": "SUCCESS", "metrics": {"llm_calls": 1}}
        res = run_with_budget({"request_id": "R1", "query": "q"}, config={"max_seconds": 10})
        self.assertEqual(res["status"], "SUCCESS")
        self.assertIn("telemetry", res)
        self.assertEqual(res["telemetry"]["terminated_by"], "completed")

    @patch("src.m03.run_pipeline", side_effect=RuntimeError("boom"))
    def test_error_returns_failed(self, _mock):
        res = run_with_budget({"request_id": "R2", "query": "q"}, config={"max_seconds": 10})
        self.assertEqual(res["status"], "FAILED")
        self.assertEqual(res["telemetry"]["terminated_by"], "error")


if __name__ == "__main__":
    unittest.main()
