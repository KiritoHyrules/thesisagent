"""Run the complete EDA without polluting the published snapshot."""
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import analyze_i2
from scripts.collect_i2 import write_csv
from src.data_engine import FIELDS


class AnalyzeTests(unittest.TestCase):
    def test_valid_corpus_without_development_matches(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / 'corpus.csv'
            row = dict.fromkeys(FIELDS, '')
            row.update(document_id='SYNTHETIC01', title='xylophonic quasar',
                       document_type='article', source='synthetic test fixture',
                       url='https://example.org/synthetic')
            write_csv(corpus, FIELDS, [row])
            before = corpus.read_bytes()
            with patch.object(analyze_i2, 'ROOT', root), patch('sys.argv',
                    ['analyze_i2', '--corpus', str(corpus)]):
                analyze_i2.main()
            out = root / 'results/i2'
            with (out / 'relevance_template.csv').open(encoding='utf-8', newline='') as f:
                reader = csv.DictReader(f)
                self.assertEqual(reader.fieldnames, analyze_i2.RELEVANCE_FIELDS)
                self.assertEqual(list(reader), [])
            evidence = json.loads((out / 'retrieval_examples.json').read_text(encoding='utf-8'))
            self.assertEqual(len(evidence['cases']), 5)
            self.assertTrue(all(case['results'] == [] for case in evidence['cases']))
            self.assertEqual(len(list((root / 'results/figures/i2').glob('*.png'))), 4)
            self.assertEqual(corpus.read_bytes(), before)
