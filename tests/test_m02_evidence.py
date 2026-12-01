import importlib.util
import unittest
from pathlib import Path
from unittest.mock import Mock

from src.m02_evidence import build_evidence


class EvidenceTests(unittest.TestCase):
    @unittest.skipUnless(
        importlib.util.find_spec("sklearn") is not None,
        "Install scikit-learn (requirements-common.lock.txt) to run real DataEngine test",
    )
    def test_real_data_engine_packs_public_corpus_hits_and_no_matches(self):
        from src.data_engine import DataEngine

        corpus = Path(__file__).resolve().parents[1] / "data/documents.csv"
        engine = DataEngine(str(corpus))
        for query, has_matches in (("aprendizaje", True), ("zxqvjunknownword", False)):
            with self.subTest(query=query):
                pack = build_evidence(engine, {"retrieval_query": query})
                self.assertEqual(bool(pack["documents"]), has_matches)
                self.assertEqual(pack["documents"], engine.retrieve(query, k=5))
                self.assertEqual(pack["statistics"]["topic"], engine.topic_stats(query))
                self.assertEqual(pack["statistics"]["corpus"], engine.corpus_stats())
                self.assertEqual(pack["corpus_version"], engine.corpus_version)
                self.assertNotIn("coverage_sufficient", pack)

    def test_evidence_uses_effective_query_and_preserves_contract(self):
        engine = Mock()
        engine.corpus_version = "public-snapshot"
        engine.retrieve.return_value = [{"document_id": "E1", "abstract": None}]
        engine.corpus_stats.return_value = {"documents": 1}
        engine.topic_stats.return_value = {"matched_count": 1}
        lines = [{"line_id": "L1"}]
        hints = [{"rule_id": "G1", "source_url": None}]
        pack = build_evidence(engine, {"retrieval_query": "transporte"}, research_lines=lines, grounding_hints=hints)
        self.assertEqual(pack, {
            "documents": [{"document_id": "E1", "abstract": None}],
            "statistics": {"corpus": {"documents": 1}, "topic": {"matched_count": 1}},
            "research_lines": lines,
            "grounding_hints": hints,
            "corpus_version": "public-snapshot",
        })
        engine.retrieve.assert_called_once_with("transporte", k=5)
        engine.topic_stats.assert_called_once_with("transporte")
        engine.corpus_stats.assert_called_once_with()

    def test_does_not_supply_coverage_opinion_for_positive_hits(self):
        engine = Mock()
        engine.corpus_version = "public-snapshot"
        engine.retrieve.return_value = [{"document_id": "E1", "score": 0.9}]
        pack = build_evidence(engine, {"retrieval_query": "coverage"})
        self.assertNotIn("coverage_sufficient", pack)
        self.assertEqual(pack["documents"], engine.retrieve.return_value)


if __name__ == "__main__":
    unittest.main()
