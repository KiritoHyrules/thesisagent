"""Bounded public metadata collection. Cache in ignored .local; --refresh requeries."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.local/i2_sources'
FIELDS = ('document_id,title,authors,year,document_type,institution,language,'
          'abstract,keywords,topic,doi,url,source,retrieved_at').split(',')
CUTOFF = '2026-11-30'
QUERIES = [('machine learning', 'aprendizaje automatico', 'IA'),
           ('data analytics', 'mineria de datos', 'Analítica de datos'),
           ('software engineering', 'ingenieria de software', 'Ingeniería de software')]


def normalize(text):
    text = unicodedata.normalize('NFKD', text.casefold())
    return ' '.join(re.sub(r'[^\w\s]', ' ', ''.join(c for c in text if not unicodedata.combining(c))).split())


def canonical_url(url):
    p = urlsplit(url.strip())
    host = p.netloc.lower()
    return urlunsplit(('https' if host in {'doi.org', 'hdl.handle.net'} else p.scheme.lower(),
                      host, p.path.rstrip('/'), p.query, ''))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


class Fetcher:
    def __init__(self, refresh=False):
        self.refresh, self.log = refresh, []

    def get(self, url):
        path = CACHE / (hashlib.sha256(url.encode()).hexdigest()+'.json')
        if path.exists() and not self.refresh:
            item = json.loads(path.read_text(encoding='utf-8'))
        else:
            time.sleep(0.35)
            request = Request(url, headers={'User-Agent': 'ThesisAgent-I2/1.0 (academic metadata sample)'})
            with urlopen(request, timeout=30) as response:
                item = {'url': url, 'final_url': response.url, 'status': response.status,
                        'retrieved_at': datetime.now(timezone.utc).isoformat(),
                        'body': response.read().decode('utf-8')}
            write_json(path, item)
        self.log.append({k: v for k, v in item.items() if k != 'body'})
        return item


def openalex_records(item, topic):
    for work in json.loads(item['body'])['results']:
        if work.get('is_retracted') or work.get('type') != 'article':
            continue
        locations = work.get('locations') or []
        licensed = any(x.get('license') in {'cc-by', 'cc0', 'public-domain'} for x in locations)
        inverted = work.get('abstract_inverted_index') or {}
        abstract = ' '.join(w for _, w in sorted((i, word) for word, positions in inverted.items()
                                                for i in positions)) if licensed else ''
        institutions = sorted({i['display_name'] for a in work.get('authorships', [])
                               for i in a.get('institutions', []) if i.get('display_name')})
        row = dict.fromkeys(FIELDS, '')
        row.update(title=work.get('title') or '',
                   authors=';'.join(a['author']['display_name'] for a in work.get('authorships', [])
                                    if a.get('author', {}).get('display_name')),
                   year=str(work.get('publication_year') or ''), document_type='article',
                   institution=';'.join(institutions), language=work.get('language') or '',
                   abstract=abstract, keywords=';'.join(k['display_name'] for k in work.get('keywords', [])),
                   topic=topic, doi=(work.get('doi') or '').removeprefix('https://doi.org/').lower(),
                   url=work['id'], source='OpenAlex', retrieved_at=item['retrieved_at'])
        yield row, {'source_id': work['id'], 'license': 'CC0 metadata',
                    'abstract_policy': 'explicit reusable work license' if abstract else 'not copied or unavailable',
                    'work_licenses': sorted({x.get('license') for x in locations if x.get('license')}),
                    'primary_url': (work.get('primary_location') or {}).get('landing_page_url')}


def alicia_record(item, topic):
    soup = BeautifulSoup(item['body'], 'html.parser')
    table = {}
    for tr in soup.select('table tr'):
        th, td = tr.find('th'), tr.find('td')
        if th and td:
            table[th.get_text(' ', strip=True).rstrip(':')] = td
    value = lambda key: table[key].get_text(' ', strip=True) if key in table else ''
    if 'tesis' not in value('Formato').lower():
        return None
    title = soup.find('meta', attrs={'name': 'DC.title'})
    if not title:
        raise ValueError('ALICIA_SCHEMA: DC.title missing')
    link = table.get('Enlace del recurso')
    primary = link.find('a', href=True)['href'] if link and link.find('a', href=True) else ''
    row = dict.fromkeys(FIELDS, '')
    row.update(title=title['content'], authors=';'.join(m['content'] for m in soup.select('meta[name="DC.creator"]')),
               year=value('Fecha de Publicación'), document_type='thesis', institution=value('Institución'),
               language={'español': 'es', 'inglés': 'en'}.get(value('Lenguaje'), value('Lenguaje')),
               topic=topic, url=item['url'], source='ALICIA / UNI-Tesis',
               keywords=';'.join(table['Materia'].stripped_strings) if 'Materia' in table else '',
               retrieved_at=item['retrieved_at'])
    return row, {'source_id': value('OAI Identifier'), 'primary_url': primary,
                 'access': value('Nivel de acceso'), 'license': 'not verified',
                 'abstract_policy': 'omitted: redistribution license not verified'}


def deduplicate(records):
    kept, provenance, excluded, seen = [], [], [], {}
    for row, origin in records:
        row = {k: str(row.get(k, '')).strip() for k in FIELDS}
        row['url'] = canonical_url(row['url'])
        row['doi'] = row['doi'].removeprefix('https://doi.org/').removeprefix('http://doi.org/').lower()
        keys = [('url', row['url']), ('title_year', normalize(row['title'])+'|'+row['year'])]
        if row['doi']:
            keys.insert(0, ('doi', row['doi']))
        if origin.get('primary_url'):
            keys.append(('primary_url', canonical_url(origin['primary_url'])))
        duplicate = next((seen[k] for k in keys if k in seen), None)
        if duplicate:
            excluded.append({'url': row['url'], 'title': row['title'], 'kept_id': duplicate,
                             'reason': 'matching DOI, URL, primary URL or normalized title/year',
                             'origin': origin, 'topic': row['topic']})
            for k in keys:
                seen[k] = duplicate
            continue
        identity = 'doi:'+row['doi'] if row['doi'] else 'url:'+row['url']
        row['document_id'] = 'D'+hashlib.sha256(identity.encode()).hexdigest()[:16]
        for k in keys:
            seen[k] = row['document_id']
        kept.append(row)
        provenance.append(dict(document_id=row['document_id'], url=row['url'], **origin))
    return sorted(kept, key=lambda r: r['document_id']), provenance, excluded


def screen_records(records):
    """Conservative thematic screening, separate from query-specific relevance judgments."""
    signals = {
        'IA': ('aprendizaje automatico', 'machine learning', 'aprendizaje profundo',
               'redes neuronales', 'vectores de soporte', 'xgboost', 'inteligencia artificial'),
        'Analítica de datos': ('mineria de datos', 'mineria de opinion', 'analitica',
                              'inteligencia de negocios', 'business intelligence', 'analisis de datos'),
        'Ingeniería de software': ('software', 'desarrollo de aplicaciones', 'sistemas de informacion'),
    }
    accepted, rejected = [], []
    for row, origin in records:
        text = normalize(row['title']+' '+row['keywords'])
        if row['document_type'] == 'thesis' and not any(s in text for s in signals[row['topic']]):
            rejected.append({'url': row['url'], 'title': row['title'], 'topic': row['topic'],
                             'reason': 'No topic signal in title/keywords; conservative scope exclusion'})
        else:
            accepted.append((row, origin))
    return accepted, rejected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true')
    args = parser.parse_args()
    fetch = Fetcher(args.refresh)
    records, failures, query_log = [], [], []
    errors = (HTTPError, URLError, TimeoutError, ValueError)
    for url in ('https://repositorio.uni.edu.pe/', 'https://alicia.concytec.gob.pe/robots.txt'):
        try:
            fetch.get(url)
        except errors as exc:
            failures.append({'url': url, 'error': str(exc)})
    visited = set()
    for en, es, topic in QUERIES:
        oa_url = 'https://api.openalex.org/works?'+urlencode({
            'search': en, 'filter': f'type:article,from_publication_date:2020-01-01,to_publication_date:{CUTOFF}',
            'per-page': 35, 'sort': 'relevance_score:desc'})
        al_url = 'https://alicia.concytec.gob.pe/vufind/Search/Results?'+urlencode({
            'lookfor': es, 'type': 'AllFields', 'filter[]': 'reponame_str:"UNI-Tesis"'})
        for source, url in [('OpenAlex', oa_url), ('ALICIA', al_url)]:
            before = len(records)
            try:
                item = fetch.get(url)
                if source == 'OpenAlex':
                    records.extend(openalex_records(item, topic))
                else:
                    soup = BeautifulSoup(item['body'], 'html.parser')
                    links = list(dict.fromkeys(urljoin(url, a['href']) for a in soup.select('a[href]')
                                 if re.fullmatch(r'/vufind/Record/[^/]+', a['href'])))
                    for link in links[:8]:
                        if link in visited:
                            continue
                        visited.add(link)
                        try:
                            parsed = alicia_record(fetch.get(link), topic)
                            if parsed:
                                records.append(parsed)
                        except errors as exc:
                            failures.append({'url': link, 'error': str(exc)})
                query_log.append({'source': source, 'url': url, 'topic': topic,
                                  'records_extracted': len(records)-before})
            except errors as exc:
                failures.append({'url': url, 'error': str(exc)})
        print(topic, len(records), 'raw records', flush=True)
    screened, scope_excluded = screen_records(records)
    clean, provenance, excluded = deduplicate(screened)
    if not clean:
        raise RuntimeError('No verified records; existing corpus left unchanged')
    write_csv(ROOT/'data/documents.csv', FIELDS, clean)
    sample = [r for source in sorted({r['source'] for r in clean})
              for r in [x for x in clean if x['source'] == source][:8]]
    write_csv(ROOT/'data/sample_documents.csv', FIELDS, sample)
    lines_url = 'https://www.fiis.uni.edu.pe/lineas-de-investigacion'
    lines = []
    try:
        item = fetch.get(lines_url)
        soup = BeautifulSoup(item['body'], 'html.parser')
        heading = soup.find(string=lambda s: s and s.strip() == 'En Ingeniería de Sistemas')
        listing = heading.parent.find_next('ol') if heading else None
        if not listing:
            raise ValueError('FIIS_SCHEMA: Systems research lines list missing')
        for li in listing.find_all('li'):
            name = li.get_text(' ', strip=True)
            lines.append({'line_id': 'L'+hashlib.sha256(name.encode()).hexdigest()[:12], 'name': name,
                          'institution': 'FIIS - Universidad Nacional de Ingeniería',
                          'scope': 'Ingeniería de Sistemas', 'status': 'preliminary',
                          'source_url': lines_url, 'retrieved_at': item['retrieved_at']})
    except errors as exc:
        failures.append({'url': lines_url, 'error': str(exc)})
    if lines:
        write_csv(ROOT/'data/research_lines.csv', list(lines[0]), lines)
    manifest = {
        'status': 'I2_LOCAL_CANDIDATE_PENDING_A03_REVIEW', 'snapshot_cutoff': CUTOFF,
        'corpus_version': hashlib.sha256((ROOT/'data/documents.csv').read_bytes()).hexdigest(),
        'raw_count': len(records), 'clean_count': len(clean),
        'excluded_count': len(excluded)+len(scope_excluded),
        'duplicate_count': len(excluded), 'scope_excluded_count': len(scope_excluded),
        'sources': query_log, 'requests': fetch.log, 'errors': failures,
        'research_lines_count': len(lines), 'sample_count': len(sample),
        'sampling': 'First 35 relevance-ranked OpenAlex articles per query (2020 through cutoff); first 8 ALICIA UNI-Tesis records per query. Convenience sample, not systematic review.',
        'topic_assignment': 'Query label; first query wins on duplicates. Not official lines or expert classification.',
        'deduplication': 'DOI, canonical URL, primary URL, normalized title+year; first record retained; exclusions require collision review.',
        'scope_screening': 'Theses require an explicit topic phrase in title/keywords (see screen_records); excludes mineral mining hits. This is not Precision@5 labeling.',
        'permissions': {'OpenAlex': 'CC0 metadata; abstracts only with explicit cc-by/cc0/public-domain work location',
                        'ALICIA': 'Bibliographic facts only; summaries omitted; full theses not downloaded',
                        'FIIS': 'Names and source link; preliminary status preserved'},
        'license_sources': ['https://help.openalex.org/data/licenses/', 'https://help.openalex.org/data/how-its-built/'],
        'limitations': ['English-heavy articles; Spanish theses; no cross-language translation',
                       'Source records fetched or returned by API; publisher/handle URLs not exhaustively checked',
                       'No human relevance labels, Precision@5, LLM integration or holdout experiment yet',
                       'UNI landing page requires JavaScript; theses obtained via ALICIA mirror'],
    }
    write_json(ROOT/'data/source_manifest.json', manifest)
    write_json(ROOT/'data/document_provenance.json', provenance)
    write_json(ROOT/'results/i2/deduplication.json', excluded)
    write_json(ROOT/'results/i2/scope_exclusions.json', scope_excluded)
    print(json.dumps({'clean': len(clean), 'lines': len(lines), 'errors': failures}, ensure_ascii=False))


if __name__ == '__main__':
    main()
