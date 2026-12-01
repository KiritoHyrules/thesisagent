"""Verify I2 development judgments and reproduce rankings without accessing holdout."""
import hashlib
import json
from pathlib import Path
from src.data_engine import DataEngine

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results/i2/relevance_development'


def main():
    packet = json.loads((OUT / 'judgments_farid.json').read_text(encoding='utf-8'))
    engine = DataEngine(ROOT / 'data/documents.csv')
    if engine.corpus_version != packet['corpus_sha256']:
        raise ValueError('Corpus hash differs from the judged snapshot')
    grouped = {}
    for row in packet['cases']:
        grouped.setdefault(row['case_id'], []).append(row)
    metrics, independent = {}, []
    for case_id, rows in sorted(grouped.items()):
        rows.sort(key=lambda row: int(row['rank']))
        if [int(row['rank']) for row in rows] != list(range(1, 6)):
            raise ValueError(f'{case_id}: expected five consecutive ranks')
        if len({row['query'] for row in rows}) != 1:
            raise ValueError(f'{case_id}: inconsistent query')
        actual = engine.retrieve(rows[0]['query'], k=5)
        if [r['document_id'] for r in actual] != [r['document_id'] for r in rows]:
            raise ValueError(f'{case_id}: retrieval ranking changed')
        for row in rows:
            label = row['human_label']
            if type(label) is not int or label not in (0, 1):
                raise ValueError(f'{case_id}: unresolved judgment')
            if row['relevant_0_or_1'] != str(label):
                raise ValueError(f'{case_id}: inconsistent label fields')
            if 'initial_judgment' not in row:
                raise ValueError(f'{case_id}: missing initial judgment')
            doc = engine.get_document(row['document_id'])
            if doc is None or any(doc[k] != row[k] for k in ('title', 'url', 'keywords', 'abstract')):
                raise ValueError(f'{case_id}: document metadata differs')
            independent.append({**{k: row[k] for k in ('case_id', 'query', 'rank', 'document_id', 'title', 'url', 'abstract', 'keywords')},
                                'human_label': None, 'evaluator': '', 'reason': '', 'source_consulted': ''})
        relevant = sum(row['human_label'] for row in rows)
        metrics[case_id] = {'query': rows[0]['query'], 'relevant': relevant,
                            'denominator': 5, 'precision_at_5': relevant / 5}
        if packet['metrics'][case_id]['precision_at_5'] != relevant / 5:
            raise ValueError(f'{case_id}: stored metric differs')
    report = {'corpus_sha256': engine.corpus_version, 'queries': metrics,
              'mean_precision_at_5': sum(m['precision_at_5'] for m in metrics.values()) / len(metrics),
              'judged_pairs': len(packet['cases']), 'ranking_reproduced': True,
              'scope': 'I2 assisted development judgments only; I3 independent review pending'}
    (OUT / 'metrics.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    # Never overwrite a human-filled evaluation: generate a separate blank template.
    (OUT / 'i3_blank_template.json').write_text(json.dumps({'cases': independent}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    names = ['judgments_farid.json', 'source_evidence.json', 'metrics.json', 'i3_blank_template.json', 'README.md']
    manifest = {name: hashlib.sha256((OUT / name).read_bytes()).hexdigest() for name in names}
    manifest['../../../scripts/verify_i2_relevance.py'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    (OUT / 'sha256_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
