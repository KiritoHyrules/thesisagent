"""Rebuild I2 quality tables, figures and retrieval evidence without network or LLM."""
import argparse
import json
from pathlib import Path
import platform
import importlib.metadata
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
from src.data_engine import DataEngine, FIELDS
from scripts.collect_i2 import ROOT, write_json, write_csv

RELEVANCE_FIELDS = ['case_id', 'query', 'rank', 'document_id', 'title', 'url',
                    'relevant_0_or_1', 'evaluator', 'reason']

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus', default=str(ROOT/'data/documents.csv'))
    args = parser.parse_args()
    engine = DataEngine(args.corpus)
    stats = engine.corpus_stats()
    frame = pd.read_csv(args.corpus, dtype=str, keep_default_na=False)
    out, figures = ROOT/'results/i2', ROOT/'results/figures/i2'
    out.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    write_json(out/'corpus_stats.json', stats)
    quality = [{'field': key, 'missing': count, 'denominator': len(frame),
                'missing_fraction': count/len(frame)} for key, count in stats['missing'].items()]
    write_csv(out/'missing.csv', list(quality[0]), quality)
    for key, distribution in stats['distributions'].items():
        write_csv(out/f'by_{key}.csv', [key, 'count'], [{key: k, 'count': v} for k, v in distribution.items()])
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11,
                         'axes.spines.top': False, 'axes.spines.right': False})
    for field, title, filename in [('year', 'Documentos por año', 'years'),
                                    ('topic', 'Categorías de consulta', 'topics'),
                                    ('document_type', 'Tipos documentales', 'types')]:
        counts = stats['distributions'][field]
        fig, ax = plt.subplots(figsize=(9, 4.8), layout='constrained')
        if field == 'year':
            bars = ax.bar(list(counts), list(counts.values()), color='#235789')
            ax.tick_params(axis='x', rotation=55)
            ax.set_ylabel('Documentos')
        else:
            bars = ax.barh(list(counts), list(counts.values()), color='#235789')
            ax.set_xlabel('Documentos')
        ax.bar_label(bars, padding=3)
        ax.margins(y=.15 if field == 'year' else .1, x=.15)
        ax.set_title(f'{title} (n={len(frame)})\nMuestra de conveniencia de OpenAlex y ALICIA', fontsize=12)
        fig.savefig(figures/f'{filename}.png', dpi=160)
        plt.close(fig)
    fig, ax = plt.subplots(figsize=(9, 5), layout='constrained')
    selected = ['abstract', 'doi', 'keywords', 'year', 'authors', 'institution', 'language']
    bars = ax.barh(selected, [stats['missing'][k] for k in selected], color='#b45f3c')
    ax.bar_label(bars, padding=3)
    ax.set_xlim(0, len(frame)*1.12)
    ax.set_xlabel('Registros con campo vacío')
    ax.set_title(f'Faltantes en el corpus (denominador={len(frame)})\nIncluye resúmenes omitidos por licencia')
    fig.savefig(figures/'missing.png', dpi=160)
    plt.close(fig)
    queries = [('I2_DEV_01', 'aprendizaje automático detección anomalías'),
               ('I2_DEV_02', 'minería de datos predicción'),
               ('I2_DEV_03', 'software engineering testing'),
               ('I2_OOV', 'zzqxyvvuun'), ('I2_EMPTY', '')]
    evidence, review = [], []
    for case_id, query in queries:
        results = engine.retrieve(query)
        evidence.append({'case_id': case_id, 'query': query, 'results': results,
                         'topic_stats': engine.topic_stats(query), 'human_relevance': 'PENDING'})
        for rank, hit in enumerate(results, 1):
            review.append({'case_id': case_id, 'query': query, 'rank': rank,
                           'document_id': hit['document_id'], 'title': hit['title'],
                           'url': hit['url'], 'relevant_0_or_1': '', 'evaluator': '', 'reason': ''})
    write_json(out/'retrieval_examples.json', {'corpus_version': engine.corpus_version,
               'purpose': 'I2 development examples; not holdout or human-rated evaluation', 'cases': evidence})
    # Generated template is separate from a human's completed judgments; never overwrite them.
    write_csv(out/'relevance_template.csv', RELEVANCE_FIELDS, review)
    write_json(out/'environment.json', {'python': platform.python_version(), 'platform': platform.platform(),
               'packages': {name: importlib.metadata.version(name) for name in
                            ('scikit-learn', 'numpy', 'scipy', 'pandas', 'matplotlib', 'beautifulsoup4')}})
    print(json.dumps({'documents': len(frame), 'corpus_version': engine.corpus_version,
                      'figures': 4, 'precision_at_5': None}, ensure_ascii=False))


if __name__ == '__main__':
    main()
