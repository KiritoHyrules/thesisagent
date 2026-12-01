"""Integration checks against the actual versioned snapshot, without network."""
import csv
import hashlib
import json
from pathlib import Path
import unittest
from src.data_engine import DataEngine
from scripts.collect_i2 import screen_records

ROOT = Path(__file__).resolve().parents[1]


class CorpusTests(unittest.TestCase):
    def test_manifest_and_provenance(self):
        path = ROOT/'data/documents.csv'
        engine = DataEngine(str(path))
        manifest = json.loads((ROOT/'data/source_manifest.json').read_text(encoding='utf-8'))
        provenance = json.loads((ROOT/'data/document_provenance.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['corpus_version'], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(manifest['clean_count'], engine.corpus_stats()['document_count'])
        self.assertEqual(manifest['raw_count'], manifest['clean_count']+manifest['excluded_count'])
        self.assertEqual({p['document_id'] for p in provenance}, set(engine._by_id))
        for p in provenance:
            r = engine.get_document(p['document_id'])
            self.assertEqual(r['url'], p['url'])
            if r['abstract']:
                self.assertTrue({'cc-by', 'cc0', 'public-domain'} & set(p['work_licenses']))

    def test_samples_and_lines(self):
        engine = DataEngine(str(ROOT/'data/documents.csv'))
        with (ROOT/'data/sample_documents.csv').open(encoding='utf-8', newline='') as f:
            samples = list(csv.DictReader(f))
        for row in samples:
            self.assertEqual(row, engine.get_document(row['document_id']))
        self.assertEqual({r['document_type'] for r in samples}, {'thesis', 'article'})
        with (ROOT/'data/research_lines.csv').open(encoding='utf-8', newline='') as f:
            lines = list(csv.DictReader(f))
        self.assertEqual(len(lines), len({r['line_id'] for r in lines}))
        self.assertTrue(all(r['status'] == 'preliminary' and r['source_url'] for r in lines))

    def test_mining_false_positive_screen(self):
        base = {'title': 'Perforación en minería subterránea', 'keywords': 'voladura',
                'document_type': 'thesis', 'topic': 'Analítica de datos', 'url': 'https://example.org/1'}
        accepted, rejected = screen_records([(base, {})])
        self.assertFalse(accepted)
        self.assertEqual(len(rejected), 1)
        base['title'] = 'Minería de datos para detectar fraude'
        accepted, rejected = screen_records([(base, {})])
        self.assertEqual(len(accepted), 1)
        self.assertFalse(rejected)

    def test_eda_totals_and_examples(self):
        stats = json.loads((ROOT/'results/i2/corpus_stats.json').read_text(encoding='utf-8'))
        engine = DataEngine(str(ROOT/'data/documents.csv'))
        self.assertEqual(stats, engine.corpus_stats())
        for distribution in stats['distributions'].values():
            self.assertEqual(sum(distribution.values()), stats['document_count'])
        examples = json.loads((ROOT/'results/i2/retrieval_examples.json').read_text(encoding='utf-8'))
        self.assertEqual(examples['corpus_version'], engine.corpus_version)
        for case in examples['cases']:
            self.assertEqual(case['results'], engine.retrieve(case['query']))


if __name__ == '__main__':
    unittest.main()
