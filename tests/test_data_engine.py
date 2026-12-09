"""Synthetic fixtures test behavior; they are never corpus evidence."""
import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import numpy as np
from src.data_engine import DataEngine, FIELDS
from scripts.collect_i2 import deduplicate, canonical_url


class DataEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'corpus.csv'
        self.rows = [self.record('D2', 'Detección de anomalías eléctricas'),
                     self.record('D1', 'Detección de anomalías eléctricas'),
                     self.record('D3', 'Software testing engineering')]
        self.save(self.rows)

    def record(self, ident, title):
        r = dict.fromkeys(FIELDS, '')
        r.update(document_id=ident, title=title, document_type='article',
                 url=f'https://example.org/{ident}', source='synthetic', topic='test')
        return r

    def save(self, rows):
        with self.path.open('w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rows)

    def engine(self):
        return DataEngine(str(self.path))

    def test_ranking_ties_and_zero_exclusion(self):
        hits = self.engine().retrieve('deteccion anomalias', 99)
        self.assertEqual([h['document_id'] for h in hits], ['D1', 'D2'])
        self.assertTrue(all(0 < h['score'] <= 1 for h in hits))
        self.assertIsNone(hits[0]['year'])
        self.assertIsNone(hits[0]['abstract'])
        json.dumps(hits, allow_nan=False)

    def test_empty_and_out_of_vocabulary(self):
        e = self.engine()
        self.assertEqual(e.retrieve('   '), [])
        self.assertEqual(e.retrieve('zzxyyvv'), [])

    def test_query_does_not_refit_or_write(self):
        e = self.engine()
        vocabulary = dict(e._vectorizer.vocabulary_)
        idf = e._vectorizer.idf_.copy()
        digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        first = e.retrieve('software')
        e.retrieve('newvocabularyword')
        self.assertEqual(first, e.retrieve('software'))
        self.assertEqual(vocabulary, e._vectorizer.vocabulary_)
        np.testing.assert_array_equal(idf, e._vectorizer.idf_)
        self.assertEqual(digest, hashlib.sha256(self.path.read_bytes()).hexdigest())

    def test_get_document_returns_copy(self):
        e = self.engine()
        self.assertIsNone(e.get_document('unknown'))
        e.get_document('D1')['title'] = 'mutated'
        self.assertNotEqual(e.get_document('D1')['title'], 'mutated')

    def test_statistics_denominators(self):
        e = self.engine()
        self.assertEqual(e.corpus_stats()['missing']['abstract'], 3)
        s = e.topic_stats('anomalias')
        self.assertEqual((s['matched_count'], s['denominator']), (2, 3))
        self.assertEqual(sum(s['topics'].values()), 2)

    def test_invalid_arguments(self):
        for k in (0, -1, True, 1.5):
            with self.subTest(k=k), self.assertRaises(ValueError):
                self.engine().retrieve('query', k)
        with self.assertRaises(TypeError):
            self.engine().retrieve(None)

    def test_empty_corpus_and_vocabulary(self):
        self.save([])
        with self.assertRaisesRegex(ValueError, 'CORPUS_EMPTY'):
            self.engine()
        self.save([self.record('D1', '!!!')])
        with self.assertRaisesRegex(ValueError, 'VOCABULARY_EMPTY'):
            self.engine()

    def test_invalid_rows(self):
        for field, value, error in [('title', '', 'REQUIRED'), ('url', 'invalid', 'URL'),
                                    ('year', 'unknown', 'YEAR'), ('document_type', 'book', 'TYPE')]:
            with self.subTest(field=field):
                row = self.record('D1', 'valid title')
                row[field] = value
                self.save([row])
                with self.assertRaisesRegex(ValueError, error):
                    self.engine()
        self.save([self.rows[0], self.rows[0]])
        with self.assertRaisesRegex(ValueError, 'DUPLICATE_ID'):
            self.engine()

    def test_bad_schema_and_ragged_csv(self):
        self.path.write_text('title\nhello\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'SCHEMA'):
            self.engine()
        self.path.write_text(','.join(FIELDS)+'\nonlyone\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'SCHEMA'):
            self.engine()

    def test_deduplication_and_stable_ids(self):
        a, b, c = [dict(r) for r in self.rows]
        a['doi'], b['doi'] = 'https://doi.org/10.123/ABC', '10.123/abc'
        a['title'], b['title'] = 'same work first source', 'same work second source'
        clean, _, excluded = deduplicate([(a, {}), (b, {}), (c, {})])
        self.assertEqual((len(clean), len(excluded)), (2, 1))
        replay, _, _ = deduplicate([(a, {}), (b, {}), (c, {})])
        self.assertEqual(clean, replay)
        self.assertEqual(canonical_url('http://hdl.handle.net/123/#page'), 'https://hdl.handle.net/123')


class SnapshotParityTests(unittest.TestCase):
    """R10: frozen corpus hash and cross-instance ranking parity on fixed queries."""

    CORPUS_HASH = "ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba"

    @classmethod
    def setUpClass(cls):
        corpus = Path(__file__).resolve().parents[1] / "data" / "documents.csv"
        cls.first = DataEngine(str(corpus))
        cls.second = DataEngine(str(corpus))
        cases = Path(__file__).resolve().parents[1] / "evaluation" / "cases_dev.csv"
        with cases.open(encoding="utf-8-sig", newline="") as stream:
            cls.dev_queries = [row["query"] for row in csv.DictReader(stream)]

    def test_corpus_hash_matches_the_frozen_snapshot(self):
        self.assertEqual(self.first.corpus_version, self.CORPUS_HASH)

    def test_cross_instance_ranking_and_scores_are_stable(self):
        queries = [*self.dev_queries, "aprendizaje", "deserción estudiantil", "   ", "zxqvjunknownword"]
        for query in queries:
            with self.subTest(query=query):
                first = self.first.retrieve(query, k=5)
                second = self.second.retrieve(query, k=5)
                self.assertEqual([h["document_id"] for h in first], [h["document_id"] for h in second])
                for left, right in zip(first, second):
                    self.assertAlmostEqual(left["score"], right["score"], places=12)
                scores = [h["score"] for h in first]
                self.assertEqual(scores, sorted(scores, reverse=True))
                self.assertEqual(first, sorted(first, key=lambda h: (-h["score"], h["document_id"])))


if __name__ == '__main__':
    unittest.main()
