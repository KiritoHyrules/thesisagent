"""I2: deterministic lexical retrieval over a versioned UTF-8 corpus."""
from collections import Counter
import csv
import hashlib
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

FIELDS = ('document_id,title,authors,year,document_type,institution,language,'
          'abstract,keywords,topic,doi,url,source,retrieved_at').split(',')


def load_documents(path: str | Path) -> list[dict]:
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != FIELDS:
            raise ValueError('CORPUS_SCHEMA: headers must match the v1 contract')
        rows = list(reader)
    if not rows:
        raise ValueError('CORPUS_EMPTY: no documents')
    seen = set()
    for i, row in enumerate(rows, 2):
        if None in row or any(v is None for v in row.values()):
            raise ValueError(f'CORPUS_SCHEMA: malformed CSV row {i}')
        row.update({k: v.strip() for k, v in row.items()})
        for key in ('document_id', 'title', 'document_type', 'url', 'source'):
            if not row[key]:
                raise ValueError(f'CORPUS_REQUIRED: row {i}, {key}')
        if row['document_id'] in seen:
            raise ValueError(f'CORPUS_DUPLICATE_ID: {row["document_id"]}')
        seen.add(row['document_id'])
        if row['document_type'] not in {'thesis', 'article', 'preprint', 'other'}:
            raise ValueError(f'CORPUS_TYPE: row {i}')
        url = urlsplit(row['url'])
        if url.scheme not in {'https', 'http'} or not url.netloc:
            raise ValueError(f'CORPUS_URL: row {i}')
        if row['year'] and (not row['year'].isascii() or not row['year'].isdigit() or len(row['year']) != 4):
            raise ValueError(f'CORPUS_YEAR: row {i}')
    return rows


class DataEngine:
    def __init__(self, path: str):
        self._documents = load_documents(path)
        self.corpus_version = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        self._by_id = {r['document_id']: r for r in self._documents}
        self._vectorizer = TfidfVectorizer(lowercase=True, strip_accents='unicode',
                                           ngram_range=(1, 2), norm='l2',
                                           sublinear_tf=True, dtype=np.float64)
        texts = [' '.join(r[k] for k in ('title', 'abstract', 'keywords')) for r in self._documents]
        try:
            self._matrix = self._vectorizer.fit_transform(texts)
        except ValueError as exc:
            raise ValueError('CORPUS_VOCABULARY_EMPTY: no usable tokens') from exc

    def corpus_stats(self) -> dict:
        n = len(self._documents)
        return {'document_count': n, 'denominator': n, 'corpus_version': self.corpus_version,
                'vocabulary_size': len(self._vectorizer.vocabulary_),
                'missing': {k: sum(not r[k] for r in self._documents) for k in FIELDS},
                'distributions': {k: dict(sorted(Counter(r[k] or 'unknown' for r in self._documents).items()))
                                  for k in ('year', 'topic', 'document_type', 'source', 'language')},
                'without_abstract': sum(not r['abstract'] for r in self._documents),
                'retrieval_text': 'title + abstract + keywords (available fields only)'}

    def retrieve(self, query: str, k: int = 5) -> list[dict]:
        if not isinstance(query, str):
            raise TypeError('query must be a string')
        if isinstance(k, bool) or not isinstance(k, int) or k < 1:
            raise ValueError('k must be a positive integer')
        if not query.strip():
            return []
        vector = self._vectorizer.transform([query])
        if vector.nnz == 0:
            return []
        scores = cosine_similarity(vector, self._matrix).ravel()
        ranked = sorted((i for i, score in enumerate(scores) if score > 0),
                        key=lambda i: (-float(scores[i]), self._documents[i]['document_id']))
        return [dict(document_id=r['document_id'], title=r['title'],
                     year=int(r['year']) if r['year'] else None,
                     abstract=r['abstract'] or None, url=r['url'],
                     score=float(np.clip(scores[i], 0, 1)))
                for i in ranked[:k] for r in [self._documents[i]]]

    def topic_stats(self, query: str) -> dict:
        matches = self.retrieve(query, k=len(self._documents))
        counts = Counter(self._by_id[r['document_id']]['topic'] or 'unknown' for r in matches)
        return {'query': query, 'filter': 'cosine_similarity > 0; all matches, not top-k',
                'matched_count': len(matches), 'denominator': len(self._documents),
                'match_fraction': len(matches) / len(self._documents),
                'topics': dict(sorted(counts.items())), 'corpus_version': self.corpus_version}

    def get_document(self, document_id: str) -> dict | None:
        record = self._by_id.get(document_id)
        return dict(record) if record is not None else None
