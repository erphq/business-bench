#!/usr/bin/env python3
"""Check the built site's local navigation, assets, headings and structured metadata.

No network requests: this checks the artifact that will be deployed, including all
pages generated from task templates. Run after `bun run build`.
"""
from collections import Counter
from check_catalogue import check_catalogue
from csv import DictReader
from datetime import date
from decimal import Decimal
from math import isclose
from statistics import median
from itertools import combinations
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
import json
import re
import sys
import struct
from hashlib import sha256
import xml.etree.ElementTree as ET

SITE = 'https://businessbench.org'
X_USERNAME = 'businessevals'
X_PROFILE = f'https://x.com/{X_USERNAME}'
DIST = Path(__file__).resolve().parents[1] / 'dist'

class Page(HTMLParser):
    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.path = path
        self.ids = []
        self.links = []
        self.anchors = []
        self.alternates = []
        self.structured_data = []
        self.related_tasks = []
        self.input_files = []
        self.h1 = 0
        self.title = ''
        self.canonical = []
        self.description = []
        self.meta = {}
        self.errors = []
        self.in_title = False
        self.in_head = False
        self.title_count = 0
        self.in_json = False
        self.json_parts = []
        self.feed(path.read_text())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get('id'):
            self.ids.append(attrs['id'])
        if tag == 'h1':
            self.h1 += 1
        if tag == 'a' and attrs.get('href'):
            self.anchors.append(attrs['href'])
        if tag == 'img' and attrs.get('srcset'):
            self.links.extend(candidate.strip().split()[0] for candidate in attrs['srcset'].split(',') if candidate.strip())
        if tag == 'a' and 'data-related-task' in attrs:
            self.related_tasks.append(attrs.get('href', ''))
        if tag == 'a' and 'data-input-file' in attrs:
            self.input_files.append(attrs.get('href', ''))
        if tag == 'head':
            self.in_head = True
        if tag == 'title' and self.in_head:
            self.in_title = True
            self.title_count += 1
        if tag == 'script' and attrs.get('type') == 'application/ld+json':
            self.in_json = True
            self.json_parts = []
        if tag == 'link' and attrs.get('rel') == 'canonical':
            self.canonical.append(attrs.get('href'))
        if tag == 'link' and attrs.get('rel') == 'alternate':
            self.alternates.append((attrs.get('type'), attrs.get('href')))
        if tag == 'meta' and attrs.get('name') == 'description':
            self.description.append(attrs.get('content', ''))
        if tag == 'meta':
            self.meta[attrs.get('name', attrs.get('property'))] = attrs.get('content', '')
        if tag == 'img' and 'alt' not in attrs:
            self.errors.append('image has no alt attribute')
        for attr in ('href', 'src'):
            if attrs.get(attr):
                self.links.append(attrs[attr])

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.in_json:
            self.json_parts.append(data)

    def handle_endtag(self, tag):
        if tag == 'head':
            self.in_head = False
        if tag == 'title':
            self.in_title = False
        if tag == 'script' and self.in_json:
            try:
                data = json.loads(''.join(self.json_parts))
                if not isinstance(data, dict) or data.get('@context') != 'https://schema.org' or not data.get('@type'):
                    self.errors.append('missing Schema.org type or context')
                else:
                    self.structured_data.append(data)
            except ValueError:
                self.errors.append('invalid JSON-LD')
            self.in_json = False


def route(path):
    name = path.relative_to(DIST).as_posix()
    if name == 'index.html':
        return '/'
    if name.endswith('/index.html'):
        return '/' + name[:-11]
    return '/' + name.removesuffix('.html')


def check_search_metadata(url, page, pages):
    failures = []
    by_type = {item['@type']: item for item in page.structured_data}
    if url == '/' and by_type.get('WebSite', {}).get('url') != SITE + '/':
        failures.append('missing website identity')
    if url == '/' and X_PROFILE not in by_type.get('WebSite', {}).get('sameAs', []):
        failures.append('missing Business Bench X profile in website identity')
    if X_PROFILE not in page.anchors:
        failures.append('missing Business Bench X profile link')
    if url not in ('/', '/404'):
        crumbs = by_type.get('BreadcrumbList', {}).get('itemListElement', [])
        if (len(crumbs) < 2 or crumbs[0].get('item') != SITE + '/' or crumbs[-1].get('item') != SITE + url
                or any(item.get('@type') != 'ListItem' or item.get('position') != i or not item.get('name')
                       or item.get('item', '').removeprefix(SITE) not in pages
                       or not item.get('item', '').startswith(SITE + '/') for i, item in enumerate(crumbs, 1))):
            failures.append('invalid or missing breadcrumb trail')
    exports = {
        '/cases': [('text/csv', SITE + '/case-index.csv')],
        '/completion/104': [('text/csv', SITE + '/study-104.csv'), ('application/json', SITE + '/study-104.json')],
    }.get(url, [])
    if Counter(page.alternates) != Counter(exports):
        failures.append('alternate links do not match the page exports')
    if exports:
        dataset = by_type.get('Dataset', {})
        files = [(d.get('encodingFormat'), d.get('contentUrl')) for d in dataset.get('distribution', [])
                 if d.get('@type') == 'DataDownload']
        if (dataset.get('url') != SITE + url or not dataset.get('name') or not dataset.get('description')
                or Counter(files) != Counter(exports)
                or any(href.removeprefix(SITE) not in page.anchors for _, href in exports)):
            failures.append('dataset metadata does not match the visible downloads')
    if not page.meta.get('og:image:alt') or page.meta.get('twitter:image:alt') != page.meta.get('og:image:alt'):
        failures.append('missing or inconsistent social image alt text')
    return failures


def check_study_exports(study):
    """Recalculate every downloadable slice from the active public ledger."""
    from zlib import crc32

    def valid_chart(path, models):
        # Check the full PNG container, including image data integrity, without Pillow.
        if not path.is_file():
            return False
        data = path.read_bytes()
        if (data[:16] != b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR'
                or data[16:24] != struct.pack('>II', 2400, 2 * (350 + 60 * models))):
            return False
        offset, image_data = 8, False
        while offset + 12 <= len(data):
            size, kind = struct.unpack_from('>I4s', data, offset)
            end = offset + 8 + size
            if end + 4 > len(data) or crc32(data[offset + 4:end]) != struct.unpack_from('>I', data, end)[0]:
                return False
            if kind == b'IEND':
                return image_data and size == 0 and end + 4 == len(data)
            if kind == b'IDAT' and size:
                image_data = True
            offset = end + 4
        return False

    errors = []
    rows = study['rows']
    attempts = rows[0]['attempts']
    processes = Counter(a['process'].lower() for a in attempts if a['process'])
    groups = {'all'} | {p for p, n in processes.items() if n > 1} | {a['category'] for a in attempts}
    keys = (groups - {'all'}) | {g + '-open' for g in groups}
    folder = DIST / 'study-104/views'
    ordered = DIST / 'study-104/order'
    orders = ('-passed', 'passed', 'median', '-median', 'cost', '-cost')
    if len(keys | {'all'}) != 24:
        errors.append('Expected 24 ranking views including all tasks and open weights')
    for ext in ('csv', 'png'):
        if {f.stem for f in folder.glob('*.' + ext)} != keys:
            errors.append(f'Unexpected collection of study views in {ext} format')
        # The default CSV is served from the original study/view URL.
        expected = {ordered / order / (key + '.' + ext) for order in orders for key in keys | {'all'}
                    if ext != 'csv' or order != '-passed'}
        unexpected = set(ordered.rglob('*.' + ext)) - expected
        if unexpected:
            errors.append(f'Unexpected ranking downloads: {sorted(str(p.relative_to(DIST)) for p in unexpected)}')
    for key in sorted(keys | {'all'}):
        path = DIST / 'study-104.csv' if key == 'all' else folder / (key + '.csv')
        if not path.is_file():
            errors.append(f'Missing export {key}')
            continue
        group = key.removesuffix('-open')
        selected = {r['model']: [a for a in r['attempts'] if group in ('all', a['category'], a['process'].lower())]
                    for r in rows}
        passes = {model: sum(a['passed'] for a in sample) for model, sample in selected.items()}
        wanted = {}
        metrics = {}
        for r in rows:
            model = r['model']
            if key.endswith('-open') and not r['open']:
                continue
            sample = selected[model]
            spend = sum(a['reported_usd'] for a in sample)
            passed = passes[model]
            rank = 1 + sum(n > passed for n in passes.values())
            latency = median(a['seconds'] for a in sample)
            metrics[model] = {'passed': passed, 'median': latency, 'cost': spend / passed if passed else None}
            for a in sample:
                wanted[model, a['task']] = (a, rank, len(sample), passed, spend, latency)
        # Match the UI's stable tie order. Filtering open weights must not change completion ranks.
        default = sorted(metrics, key=lambda m: (-passes[m], metrics[m]['median']))
        originals = {m: [] for m in default}
        with path.open(newline='') as data:
            reader = DictReader(data)
            header = reader.fieldnames
            baseline = list(reader)
            for row in baseline:
                record = wanted.pop((row['model_id'], row['task']), None)
                if not record:
                    errors.append(f'{key}: unexpected or duplicate attempt')
                    break
                a, rank, count, passed, spend, latency = record
                originals[row['model_id']].append(row)
                if (row['status'] != a['status'] or row['response_sha256'] != a['response_sha256']
                        or row['prompt_sha256'] != a['prompt_sha256'] or row['started_utc'] != a['started']
                        or float(row['reported_usd']) != a['reported_usd'] or float(row['seconds']) != a['seconds']
                        or [int(row[k]) for k in ('rank', 'tasks', 'passed_tasks')] != [rank, count, passed]
                        or not isclose(float(row['total_usd']), spend, abs_tol=1e-12)
                        or float(row['median_seconds']) != latency or float(row['rate']) != passed/count
                        or (not isclose(float(row['cost_per_pass_usd']), spend/passed) if passed else row['cost_per_pass_usd'] != '')):
                    errors.append(f'{key}: export mismatch for {row["model_id"]} on {row["task"]}')
                    break
        if wanted:
            errors.append(f'{key}: missing {len(wanted)} current attempts')
            continue
        if [(r['model_id'], r['task']) for r in baseline] != [(m, a['task']) for m in default for a in selected[m]]:
            errors.append(f'{key}: incorrect default completion or task order')
        if key != 'all' and not valid_chart(folder / (key + '.png'), len(default)):
            errors.append(f'{key}: invalid study view PNG')
        for order in orders:
            png = ordered / order / (key + '.png')
            if not valid_chart(png, len(default)):
                errors.append(f'{order}/{key}: missing or invalid ordered PNG')
            if order == '-passed':
                continue
            csv_path = ordered / order / (key + '.csv')
            if not csv_path.is_file():
                errors.append(f'{order}/{key}: missing ordered CSV')
                continue
            metric = order.lstrip('-')
            direction = -1 if order.startswith('-') else 1

            def sort_value(model):
                value = metrics[model][metric]
                return (value is None, direction * value if value is not None else 0)

            # Compare every field in every attempt, including the original tied rank.
            expected_rows = [r for model in sorted(default, key=sort_value) for r in originals[model]]
            with csv_path.open(newline='') as data:
                exported = DictReader(data)
                if exported.fieldnames != header or list(exported) != expected_rows:
                    errors.append(f'{order}/{key}: incorrect CSV order or changed attempt records')
    return errors


def main():
    pages = {route(p): Page(p) for p in sorted(DIST.rglob('*.html'))}
    if not pages:
        sys.exit('No built pages; run bun run build first.')
    errors = []
    titles = Counter(p.title for p in pages.values())
    descriptions = Counter(p.description[0] for p in pages.values() if p.description)
    task_data = json.loads((DIST.parent / 'src/data/tasks.json').read_text())
    task_routes = {
        f'/{prefix}/{task["id"]}'
        for track, prefix in [('desk', 'tasks'), ('build', 'build'), ('process', 'process')]
        for task in task_data[track]
    }
    incoming_related = Counter()
    for url, page in pages.items():
        failures = list(page.errors)
        failures += [f'duplicate id #{k}' for k, n in Counter(page.ids).items() if n > 1]
        if page.h1 != 1:
            failures.append(f'expected one h1, found {page.h1}')
        if page.title_count != 1 or not page.title or titles[page.title] != 1:
            failures.append('missing or duplicate page title')
        if page.canonical != ([] if url == '/404' else [SITE + url]):
            failures.append(f'canonical does not match route {url}')
        failures.extend(check_search_metadata(url, page, pages))
        if url in task_routes:
            related = page.related_tasks
            if len(set(related)) != 4 or url in related or any(target not in task_routes for target in related):
                failures.append('expected four distinct related task links without self-links')
            incoming_related.update(set(related))
        for link in page.input_files:
            prefix = 'https://github.com/erphq/business-bench/blob/main/'
            if not link.startswith(prefix) or not (DIST.parent.parent / unquote(link[len(prefix):])).is_file():
                failures.append(f'input file link does not resolve in the repository: {link}')
        if len(page.description) != 1 or not page.description[0].strip():
            failures.append('missing or duplicate description')
        elif descriptions[page.description[0]] != 1:
            failures.append('description shared with another page')
        if ('noindex' in page.meta.get('robots', '')) != (url == '/404'):
            failures.append('unexpected indexing directive')
        image = SITE + '/og.png'
        if url.startswith('/models/study/'):
            slug = url.split('/')[-1]
            image = f'{SITE}/study-104/previews/{slug}.png'
            if f'/study-104/{slug}.png' not in page.links:
                failures.append('missing model profile chart')
        elif url.startswith('/vs/'):
            pair = url.split('/')[-1]
            image = f'{SITE}/matchups/{pair}.png'
            for ext in ('png', 'csv'):
                if f'/matchups/{pair}.{ext}' not in page.links:
                    failures.append(f'missing model comparison {ext} download')
        elif url.startswith('/compare/'):
            group = url.removeprefix('/compare/')
            html = page.path.read_text()
            if '/' in group or 'data-study-group=' not in html:
                failures.append('unexpected comparison route')
            if 'data-uncovered' in html:
                if 'data-group-model=' in html:
                    failures.append('uncovered group has a ranking')
            else:
                image = f'{SITE}/study-104/previews/group-{group}.png'
                if html.count('data-group-model=') != 7:
                    failures.append('incomplete study comparison')
                for ext in ('csv', 'png'):
                    if f'/study-104/views/{group}.{ext}' not in page.links:
                        failures.append(f'missing {group} {ext} download')
        elif url in ('/', '/leaderboard', '/compare', '/models', '/completion/104', '/research', '/pricing', '/cost-calculator',
                     '/results', '/analysis', '/methods', '/reproduce', '/paper', '/roadmap', '/audit'):
            image = SITE + '/study-104-preview.png'
            if url in ('/', '/models', '/completion/104', '/research', '/pricing', '/cost-calculator', '/results'):
                for target in ('/study-104.csv', '/study-104.png'):
                    if target not in page.links:
                        failures.append(f'missing 104-task download {target}')
        preview = DIST / image.removeprefix(SITE + '/')
        if not preview.is_file() or preview.read_bytes()[16:24] != struct.pack('>II', 1200, 630):
            failures.append(f'missing or incorrectly sized preview {image}')
        for key, expected in {
            'og:title': page.title, 'twitter:title': page.title,
            'og:description': page.description[0] if page.description else '',
            'twitter:description': page.description[0] if page.description else '',
            'og:url': SITE + url,
            'og:image': image, 'twitter:image': image,
            'twitter:card': 'summary_large_image',
            'twitter:site': f'@{X_USERNAME}',
        }.items():
            if page.meta.get(key) != expected:
                failures.append(f'{key} does not match page metadata')
        for link in set(page.links):
            parsed = urlsplit(urljoin(SITE + url, link))
            if parsed.scheme not in ('http', 'https') or parsed.netloc != urlsplit(SITE).netloc:
                continue
            target = unquote(parsed.path).rstrip('/') or '/'
            if target in pages:
                if parsed.fragment and unquote(parsed.fragment) not in pages[target].ids:
                    failures.append(f'broken fragment {link}')
            elif not (DIST / target.lstrip('/')).is_file():
                failures.append(f'missing local target {link}')
        errors.extend(f'{url}: {f}' for f in failures)
    errors.extend(f'{url}: no incoming related-task links' for url in sorted(task_routes) if not incoming_related[url])
    paired = json.loads((DIST / 'study-104.json').read_text())
    study_records = json.loads((DIST.parent / 'src/data/study104.json').read_text())
    expected = json.loads((DIST.parent.parent / 'studies/text104/plan.json').read_text())
    if len(paired['rows']) != 7 or set(r['id'] for r in paired['rows']) != set(expected['cells']):
        errors.append('All seven paired runs are required for release')
    if [a for r in sorted(paired['rows'],key=lambda r:expected['cells'].index(r['id'])) for a in r['attempts']] != study_records:
        errors.append('Study export differs from verified source')
    slug = 'gemini-4-neon-vs-gpt-6-3-astra'
    matchup = '/vs/' + slug
    chart = f'/matchups/{slug}-chart.png'
    png = DIST / chart.lstrip('/')
    if matchup not in pages or chart not in pages[matchup].links or not png.is_file() or png.read_bytes()[16:24] != struct.pack('>II', 2400, 1260):
        errors.append('Missing or invalid full-size Neon vs Astra comparison')
    with (DIST / 'matchups' / (slug + '.csv')).open(newline='') as data:
        comparisons = list(DictReader(data))
    if len(comparisons) != len(expected['tasks']) or {r['task'] for r in comparisons} != set(expected['tasks']):
        errors.append('Missing or duplicate paired task in Neon vs Astra CSV')
    receipts = {(a['cell'], a['task']): a for a in study_records}
    for row in comparisons:
        for model in ('neon', 'astra'):
            attempt = receipts.get((model, row['task']))
            if (not attempt or row['prompt_sha256'] != attempt['prompt_sha256']
                    or row[model + '_status'] != attempt['status']
                    or Decimal(row[model + '_reported_usd']) != Decimal(str(attempt['reported_usd']))
                    or row[model + '_response_sha256'] != attempt['response_sha256']):
                errors.append(f'Comparison export does not match {model} on {row["task"]}')
    for row in paired['rows']:
        if len(row['attempts']) != 104 or {a['task']:a['prompt_sha256'] for a in row['attempts']} != {k:v['prompt_sha256'] for k,v in expected['tasks'].items()}:
            errors.append('Unmatched 104-task prompts')
        chart = DIST / 'study-104' / (row['id'] + '.png')
        if not chart.is_file() or chart.read_bytes()[16:20] != struct.pack('>I',2400):
            errors.append(f'Missing or invalid chart {chart}')
    for name, size in [('study-104.png', (3480,2540)), ('study-104-speed.png', (3480,2540)), ('study-104-preview.png',(1200,630))]:
        chart = DIST / name
        if not chart.is_file() or chart.read_bytes()[16:24] != struct.pack('>II',*size):
            errors.append(f'Invalid dimensions for {name}')
    study_dir = DIST.parent.parent / 'studies/text104'
    hashes = json.loads((study_dir / 'study-104-hashes.json').read_text())
    for asset in (study_dir/'frontier.cjs', DIST.parent/'src/data/study104.json', DIST.parent/'src/data/study104-display.json', DIST/'study-104.png', DIST/'study-104-speed.png'):
        if hashes.get(asset.name) != sha256(asset.read_bytes()).hexdigest():
            errors.append(f'Stale 104-task publication, regenerate both charts and hashes for {asset.name}')
    for a,b in combinations(sorted(expected['cells']),2):
        chart = DIST/'study-104'/'pairs'/f'{a}-vs-{b}.png'
        if not chart.is_file() or not chart.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'):
            errors.append(f'Missing or invalid matchup chart {chart}')
    errors.extend(check_catalogue(DIST))
    # Catch retired content even if no current page links to it. The task
    # specifications themselves can contain accounting periods in September.
    stale = re.compile(
        r'archived agent|agent archive|historical results|September agent|September 2026 study|'
        r'(?:16|28) Sept(?:ember)? 2026|2026-09-(?:16|28)|GPT-(?:5[.]6|6) sol|'
        r'ERP pilot|eight-task pilot|repeatability[.]csv|results/latest/attempts',
        re.IGNORECASE)
    allowed_files = {'study-104.csv', 'study-104.json', 'study-104.png', 'study-104-speed.png',
                     'study-104-preview.png', 'case-index.csv', 'search-index.json', 'og.png',
                     'apple-touch-icon.png','icon-192.png','icon-512.png',
                     f'matchups/{slug}.csv', f'matchups/{slug}.png', f'matchups/{slug}-chart.png'}
    for asset in DIST.rglob('*'):
        if not asset.is_file():
            continue
        name = asset.relative_to(DIST).as_posix()
        if asset.suffix in ('.csv', '.json', '.png') and name not in allowed_files and not name.startswith('study-104/'):
            errors.append(f'Unexpected public data or image outside the current study: {name}')
        if asset.suffix in ('.html', '.js', '.json', '.xml', '.csv'):
            match = stale.search(asset.read_text())
            if match:
                errors.append(f'{name}: retired study content {match.group()!r}')
    errors.extend(check_study_exports(paired))
    day = date.fromisoformat(paired['date'])
    label = f'{day.day} {day.strftime("%b %Y")}'
    for url, page in pages.items():
        if url in ('/404', '/cases', '/process') or url.startswith(('/build/', '/process/')):
            continue
        if label not in page.path.read_text():
            errors.append(f'{url}: missing current study date {label}')
        for item in page.structured_data:
            if 'datePublished' in item and item['datePublished'] != paired['date']:
                errors.append(f'{url}: publication date disagrees with study records')
    search = json.loads((DIST / 'search-index.json').read_text())
    search_urls = [entry[0] for entry in search]
    if set(search_urls) != set(pages) - {'/404'}:
        errors.append('All and only current, indexable pages must appear in search')
    if matchup not in search_urls:
        errors.append('Neon vs Astra comparison missing from search')
    if len(set(search_urls)) != len(search_urls) or set(search_urls) - pages.keys():
        errors.append('search index has duplicate or unresolved URLs')
    profiles = {'/models/study/' + cell for cell in expected['cells']}
    if {url for url in pages if url.startswith('/models/study/')} != profiles or profiles - set(search_urls):
        errors.append('Expected one searchable profile per study model')
    for task in task_routes:
        if task.startswith('/tasks/'):
            links = profiles.intersection(pages[task].links)
            included = task.removeprefix('/tasks/') in expected['tasks']
            if links != (profiles if included else set()):
                errors.append(f'{task}: incorrect December model coverage')
    if task_routes - set(search_urls):
        errors.append('search index is missing benchmark tasks')
    # Every public page must be reachable through server-rendered links,
    # without JavaScript or a sitemap.
    visited = set()
    pending = ['/']
    while pending:
        url = pending.pop()
        if url in visited or url not in pages:
            continue
        visited.add(url)
        for link in pages[url].anchors:
            target = urlsplit(urljoin(SITE + url, link))
            if target.netloc == urlsplit(SITE).netloc:
                pending.append(unquote(target.path).rstrip('/') or '/')
    errors.extend(f'{url}: unreachable from homepage links' for url, page in pages.items()
                  if 'noindex' not in page.meta.get('robots', '') and url not in visited)
    # Check the generated XML against the complete built route inventory, rather
    # than assuming the sitemap integration discovered every dynamic task page.
    ns = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
    try:
        index = ET.parse(DIST / 'sitemap-index.xml')
        sitemap_urls = [el.text for el in index.findall('s:sitemap/s:loc', ns)]
        if not sitemap_urls:
            errors.append('sitemap index has no child sitemaps')
        locations = []
        for sitemap_url in sitemap_urls:
            parsed = urlsplit(sitemap_url)
            if not sitemap_url.startswith(SITE + '/') or parsed.query or parsed.fragment:
                errors.append(f'invalid child sitemap URL: {sitemap_url}')
                continue
            child = ET.parse(DIST / parsed.path.lstrip('/'))
            locations.extend(el.text for el in child.findall('s:url/s:loc', ns))
        expected = {SITE + url for url, page in pages.items() if 'noindex' not in page.meta.get('robots', '')}
        actual = set(locations)
        errors.extend(f'sitemap missing page: {url}' for url in sorted(expected - actual))
        errors.extend(f'sitemap contains noncanonical or nonindexable URL: {url}' for url in sorted(actual - expected))
        if len(locations) != len(actual):
            errors.append('sitemap contains duplicate URLs')
        if f'Sitemap: {SITE}/sitemap-index.xml' not in (DIST / 'robots.txt').read_text():
            errors.append('robots.txt does not advertise the sitemap index')
    except (ET.ParseError, OSError) as exc:
        errors.append(f'sitemap or robots.txt is missing or invalid: {exc}')
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        sys.exit(f'{len(errors)} site integrity error(s) in {len(pages)} pages')
    print(f'Verified {len(pages)} pages: links, input files, related tasks, homepage reachability, assets, metadata and sitemap coverage')

if __name__ == '__main__':
    main()
