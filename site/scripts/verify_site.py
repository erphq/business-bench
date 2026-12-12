#!/usr/bin/env python3
"""Check the built site's local navigation, assets, headings and structured metadata.

No network requests: this checks the artifact that will be deployed, including all
pages generated from task templates. Run after `bun run build`.
"""
from collections import Counter
from check_catalogue import check_catalogue
from csv import DictReader
from decimal import Decimal
from itertools import combinations
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
import json
import sys
import struct
from hashlib import sha256
import xml.etree.ElementTree as ET

SITE = 'https://businessbench.org'
DIST = Path(__file__).resolve().parents[1] / 'dist'

class Page(HTMLParser):
    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.path = path
        self.ids = []
        self.links = []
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
                json.loads(''.join(self.json_parts))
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
        if page.canonical != [SITE + url]:
            failures.append(f'canonical does not match route {url}')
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
            image = SITE + '/study-104-preview.png'
            slug = url.split('/')[-1]
            if f'/study-104/{slug}.png' not in page.links:
                failures.append('missing model profile chart')
        elif url.startswith('/models/'):
            image = SITE + '/previews/' + url.split('/')[-1] + '.png'
        elif url.startswith('/vs/'):
            pair = url.split('/')[-1]
            image = f'{SITE}/matchups/{pair}.png'
            for ext in ('png', 'csv'):
                if f'/matchups/{pair}.{ext}' not in page.links:
                    failures.append(f'missing model comparison {ext} download')
        elif url == '/' or url.startswith('/compare/'):
            group, _, model = ('all' if url == '/' else url.removeprefix('/compare/')).partition('/')
            slug = ('' if group == 'all' else group + '-') + (model or 'all')
            image = f'{SITE}/previews/{slug}.png'
            for name, size in [(f'previews/{slug}.png', (1200, 630)), (f'charts/{slug}.png', None)]:
                png = DIST / name
                header = png.read_bytes()[:24] if png.is_file() else b''
                if len(header) != 24 or not header.startswith(b'\x89PNG\r\n\x1a\n'):
                    failures.append(f'missing or invalid chart {name}')
                elif size and struct.unpack('>II', header[16:24]) != size:
                    failures.append(f'unexpected dimensions for {name}')
            for target in (f'/charts/{slug}.png', f'/charts/{group}.csv'):
                if target not in page.links:
                    failures.append(f'missing comparison download {target}')
        if url in ('/', '/models', '/completion/104', '/research', '/pricing', '/cost-calculator'):
            image = SITE + '/study-104-preview.png'
            if url != '/research':
                for target in ('/study-104.csv', '/study-104.png'):
                    if target not in page.links:
                        failures.append(f'missing 104-task download {target}')
            elif '/completion/104' not in page.links:
                failures.append('missing current study')
        if url in ('/completion', '/completion/8192', '/research'):
            study = 'frontier' if url == '/completion/8192' else 'extended'
            if url != '/research': image = SITE + f'/{study}-preview.png'
            for target in (f'/{study}.csv', f'/{study}.png'):
                if target not in page.links:
                    failures.append(f'missing task completion download {target}')
        if url == '/pricing':
            if '/process-costs.png' not in page.links:
                failures.append('missing process chart')
            for link in ('/process-costs.csv', '/prices.csv', '/prices.png'):
                if link not in page.links:
                    failures.append(f'missing pricing file {link}')
        if image != SITE + '/og.png':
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
    direct = json.loads((DIST / 'completion.json').read_text())
    if direct != json.loads((DIST.parent / 'src/data/direct-pilot.json').read_text()):
        errors.append('Public task completion ledger differs from source')
    for study in ('frontier', 'extended'):
        ledgers = json.loads((DIST / (study+'.json')).read_text())
        sources = sorted((DIST.parent / 'src/data' / study).glob('*.json'))
        if not ledgers or ledgers != [json.loads(p.read_text()) for p in sources]:
            errors.append(f'Mismatched {study} API records')
        names = [study+'.png']
        names.extend(f'{study}/{l["cells"][0]}.png' for l in ledgers)
        for name in names:
            if not (DIST / name).is_file() or (DIST / name).read_bytes()[16:20] != struct.pack('>I', 2400):
                errors.append(f'Invalid full-size chart {name}')
    search = json.loads((DIST / 'search-index.json').read_text())
    search_urls = [entry[0] for entry in search]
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
        for link in pages[url].links:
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
