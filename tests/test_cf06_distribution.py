"""CF-06: packaged distribution, manifest integrity, allowlist and residual risks."""

import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts import build_distribution as dist

ROOT = Path(__file__).resolve().parents[1]


class DistributionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bundle = ROOT / "results" / "dist" / "ThesisAgent_Colab.zip"
        if not bundle.is_file():
            from scripts.build_colab_bundle import build as build_bundle

            build_bundle()
        cls.temp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.temp.name)
        cls.summary = dist.build(cls.out)
        cls.package = Path(cls.summary["package"])

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_monolith_is_single_runtime_without_src_imports(self):
        text = (self.package / "main.py").read_text(encoding="utf-8")
        offenders = [line for line in text.splitlines() if line.strip().startswith(("from src", "import src"))]
        self.assertEqual(offenders, [])
        self.assertGreater(len(text.splitlines()), 5000)

    def test_manifest_hashes_every_file_and_does_not_hash_itself(self):
        manifest = json.loads((self.package / "MANIFEST.json").read_text(encoding="utf-8"))
        paths = [item["path"] for item in manifest["files"]]
        self.assertNotIn("MANIFEST.json", paths)
        self.assertEqual(len(paths), len(set(paths)))
        for item in manifest["files"]:
            target = self.package / item["path"]
            self.assertTrue(target.is_file(), item["path"])
            self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), item["sha256"])
        self.assertEqual(manifest["release_commit"], dist._git("rev-parse", "HEAD"))
        self.assertEqual(manifest["corpus_sha256"],
                         "ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba")

    def test_zip_allowlist_has_no_forbidden_or_duplicate_entries(self):
        for key in ("app_zip", "academic_zip"):
            path = Path(self.summary[key]["path"])
            with zipfile.ZipFile(path) as archive:
                names = [member.filename for member in archive.infolist()]
            self.assertEqual(len(names), len(set(names)))
            for name in names:
                parts = Path(name).parts
                self.assertNotIn("..", parts)
                self.assertFalse(Path(name).is_absolute())
                self.assertFalse({".venv", ".git", "holdout", "private", "__pycache__"} & set(parts))
                self.assertNotIn(".env", name)

    def test_academic_support_contains_notebook_guide_and_bundle(self):
        academic = Path(self.summary["academic"])
        for name in ("ThesisAgent_Analitica_CRISP_MLQ.ipynb", "GUIA_COLAB.md",
                     "requirements-analytic.txt", "ThesisAgent_Colab.zip", "integration_manifest.json"):
            self.assertTrue((academic / name).is_file(), name)

    def test_integration_manifest_links_release_and_limitations(self):
        manifest = json.loads((self.package / "evidencias" / "integration_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["snapshot_commit"], "30a0c915c80aba1d8f6b3fb1b07655c5a4215e7b")
        self.assertEqual(manifest["corpus_sha256"],
                         "ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba")
        self.assertIn("c20c443", manifest["v03_source"])
        self.assertEqual(len(manifest["monolith"]["sha256"]), 64)
        self.assertTrue(manifest["limitations"])
        self.assertIn("R15", manifest["criteria"])

    def test_secret_scan_is_clean_and_detects_a_canary(self):
        self.assertFalse(self.summary["secret_scan"]["secret_found"])
        with tempfile.TemporaryDirectory() as td:
            canary = Path(td) / "leak.txt"
            canary.write_text("LLM_API_KEY = 'AIza" + "x" * 35 + "'", encoding="utf-8")
            scan = dist._scan_secrets(Path(td))
        self.assertTrue(scan["secret_found"])
        self.assertGreater(scan["patterns"]["google_api_key"], 0)

    def test_residual_risk_matrix_covers_op01_to_op22(self):
        text = (self.package / "evidencias" / "RIESGOS_OP.md").read_text(encoding="utf-8")
        rows = [line for line in text.splitlines() if line.startswith("| OP")]
        self.assertEqual(len(rows), 22)
        for index in range(1, 23):
            self.assertIn(f"OP{index:02d}", text)
        self.assertNotIn("riesgo cero", text.lower())

    def test_student_readme_covers_the_required_use_cases(self):
        readme = (self.package / "README.md").read_text(encoding="utf-8")
        for token in ("Doble clic", "Modo local", "Modo vivo", "CLI", "Notebook académico",
                      "Privacidad", "Problemas frecuentes", "18 intentos", "No envíes datos personales"):
            self.assertIn(token, readme)
        self.assertNotIn("AIza", readme)


if __name__ == "__main__":
    unittest.main()
