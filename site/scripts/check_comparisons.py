"""Run browser acceptance checks against a local build or the public leaderboard.

Requires the Python playwright package and its Chromium browser.
"""
import argparse
import csv
import io
import json
from math import ceil
from decimal import Decimal
from urllib.parse import urlparse, parse_qs

from playwright.sync_api import sync_playwright

STUDY_TITLE = 'Model performance across business processes'
STUDY_MODELS = 7
CHART_TASKS = 104
NEON_ASTRA = '/vs/gemini-4-neon-vs-gpt-6-3-astra'


def check(browser, site, width):
    mobile = width < 700
    context = browser.new_context(
        viewport={"width": width, "height": 920}, is_mobile=mobile, has_touch=mobile,
        permissions=["clipboard-read", "clipboard-write"],
    )
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))

    def visit(path):
        response = page.goto(site + path)
        assert response.status == 200, (path, response.status)
        assert page.evaluate("document.body.scrollWidth <= innerWidth"), (path, width)

    def download(path):
        with page.expect_download() as event:
            page.locator(f'a[download][href="{path}"]').first.click()
        return event.value.path().read_bytes()

    def check_csv(path, models, tasks):
        attempts = list(csv.DictReader(io.StringIO(download(path).decode())))
        assert len(attempts) == models * tasks
        assert {row['requested_limit'] for row in attempts} == {'32768'}
        assert len({row['model_id'] for row in attempts}) == models
        assert len({row['task'] for row in attempts}) == tasks
        assert len({(row['model_id'], row['task']) for row in attempts}) == len(attempts)
        assert all(float(row['reported_usd']) > 0 for row in attempts)
        return attempts

    def copied(button):
        button.click()
        button.get_by_text('Copied', exact=True).wait_for()
        return page.evaluate('navigator.clipboard.readText()')

    def check_study_routes(records):
        visit('/models')
        for r in records:
            assert page.is_visible(f'main a[href="/models/study/{r["id"]}"]')
        page.locator('.open-search').click()
        page.fill('#site-query', 'Gemini 4 Neon')
        page.locator('#site-matches a[href="/models/study/neon"]').wait_for()
        page.keyboard.press("Enter")
        page.wait_for_url("**/models/study/neon")
        for row in records:
            visit('/models/study/' + row['id'])
            assert page.inner_text('h1') == row['name']
            assert f"{row['passed']} of 104 tasks passed" in page.inner_text('article dl')
            assert page.locator('article .pairs a').count() == len(records) - 1
            target = page.locator(f'article .pairs a[href="{NEON_ASTRA}"]')
            if row['id'] in ('neon', 'astra'):
                assert ('Astra' if row['id'] == 'neon' else 'Neon') in target.inner_text()
            else:
                assert not target.count()
            assert page.locator('.pass-bar').evaluate_all("""bars => bars.length > 0 && bars.every(bar =>
                bar.getBoundingClientRect().right <= bar.parentElement.getBoundingClientRect().right)""")
        visit('/tasks?study=104#desk')
        assert page.input_value('#task-track') == 'study-104'
        assert page.locator('tr[data-task-row]:visible').count() == CHART_TASKS
        assert page.locator('.study-result:visible').count() == CHART_TASKS
        page.fill('#task-query', 'address-standardize')
        assert page.locator('tr[data-task-row]:visible').count() == 1
        page.click('#task-reset')
        assert page.locator('tr[data-task-row]:visible').count() == 216
        page.select_option('#task-track', 'accounting')
        assert page.locator('tr[data-task-row]:visible').count() == 50
        assert parse_qs(urlparse(page.url).query) == {'process': ['accounting']}
        for track, count in [('build', 20), ('process', 9)]:
            page.select_option('#task-track', track)
            assert page.locator('tr[data-task-row]:visible').count() == count
        visit('/tasks/bank-statement-pdf#study-104')
        assert 'PDF' in page.inner_text('[data-task-study=excluded]')
        assert not page.locator('[data-study-model]').count()
        visit('/tasks/refund-apology-letter#study-104')
        assert page.is_visible('[data-task-study=included]')
        assert page.is_visible('[data-grader-note]')
        for r in records:
            attempt = next(a for a in r['attempts'] if a['task'] == 'refund-apology-letter')
            assert page.get_attribute(f'tr[data-study-model="{r["id"]}"]', 'data-status') == attempt['status']
        visit('/process')
        assert page.is_visible('main a[href="/process/spec"]')
        visit('/process/payment-run')
        assert page.is_visible('#checks') and page.is_visible('#handbook')
        visit('/build/crm-sales-pipeline')
        assert page.is_visible('[data-input-file]')

    def check_groups(records):
        processes = ['accounting', 'procurement', 'inventory', 'manufacturing', 'sales', 'hr', 'finance']
        categories = ['spreadsheet', 'bookkeeping', 'reports', 'reformatting', 'extraction', 'drafting', 'tooling']
        for group in processes + categories:
            visit('/compare/' + group)
            kind = 'process' if group in processes else 'category'
            attempts = {r['id']: [a for a in r['attempts'] if a[kind].lower() == group] for r in records}
            count = len(attempts['neon'])
            rows = page.locator('tr[data-group-model]')
            if count == 0 or (kind == 'process' and count == 1):
                assert page.is_visible('[data-uncovered]') and not rows.count(), group
                continue
            assert rows.count() == STUDY_MODELS, group
            for model, sample in attempts.items():
                row = page.locator(f'tr[data-group-model="{model}"]')
                passed = sum(a['passed'] for a in sample)
                assert f'{passed}/{count}' in row.inner_text(), (group, model)
            asset = '/study-104/views/' + group
            for ext in ('.png', '.csv'):
                assert page.is_visible(f'main a[download][href="{asset + ext}"]'), group
            assert page.is_visible(f'main a[href="/completion/104?{kind}={group}#study-104"]'), group
            assert page.locator('main a[href^="/tasks/"]').count() >= count, group

    def check_costs(records):
        for path in ('/pricing', '/cost-calculator'):
            visit(path)
            calc = path == '/cost-calculator'
            root = page.locator('#measured')
            group = root.locator('select[name=group]')
            assert group.input_value() == 'all'
            assert root.locator('[data-cost-model]:visible').count() == STUDY_MODELS
            for invalid in ('0', '1.5', '1000001'):
                page.fill('#successes', invalid)
                assert page.is_disabled('[data-share-budget]')
                assert root.locator('[data-project]').all_inner_texts() == ['—'] * STUDY_MODELS
            page.fill('#successes', '457')
            for r in records:
                cost = sum(a['reported_usd'] for a in r['attempts']) * 457 / r['passed']
                assert root.locator(f'[data-cost-model="{r["id"]}"] [data-project]').inner_text() == f'${cost:,.2f}'
            if calc:
                page.select_option('#budget-model', 'astra')
            else:
                failed = sum(a['reported_usd'] for r in records for a in r['attempts'] if not a['passed'])
                assert f'${failed:,.2f}' in page.inner_text('#failed-spend')
            group.select_option('accounting')
            assert '30 tasks' in root.locator('#sample').inner_text()
            asset = '/study-104/views/accounting'
            assert root.locator('[data-cost-csv]').get_attribute('href') == asset + '.csv'
            assert root.locator('[data-cost-png]').get_attribute('href') == asset + '.png'
            assert {a['process'] for a in check_csv(asset + '.csv', STUDY_MODELS, 30)} == {'Accounting'}
            assert download(asset + '.png').startswith(b'\x89PNG')
            assert root.locator('[data-cost-ranking]').get_attribute('href') == '/completion/104?process=accounting#study-104'
            page.click('[data-share-budget]')
            page.get_by_text('Estimate copied', exact=True).wait_for()
            link = page.evaluate('navigator.clipboard.readText()')
            assert link.startswith(site + path + '?') and link.endswith('#measured'), link
            expected = {'passes': ['457'], 'group': ['accounting']}
            if calc:
                expected['model'] = ['astra']
            assert parse_qs(urlparse(link).query) == expected
            page.goto("about:blank")  # Check a fresh visit, even when sharing updates the URL in place.
            visit(link[len(site):])
            assert page.input_value('#successes') == '457' and group.input_value() == 'accounting'
            for r in records:
                sample = [a for a in r['attempts'] if a['process'] == 'Accounting']
                passed = sum(a['passed'] for a in sample)
                projected = sum(a['reported_usd'] for a in sample) * 457 / passed
                row = root.locator(f'[data-cost-model="{r["id"]}"]')
                assert row.locator('[data-project]').inner_text() == f'${projected:,.2f}'
                if calc and r['id'] == 'astra':
                    assert page.input_value('#budget-model') == r['id']
                    assert page.inner_text('#budget-total') == f'${projected:,.2f}'
                    assert page.inner_text('#budget-attempts') == f'{ceil(457 * len(sample) / passed):,}'
            group.select_option('reports')
            assert 'Small sample' in page.inner_text('#sample')
            assert root.locator('[data-cost-model=sonnet] [data-project]').inner_text() == '—'
            assert page.evaluate("document.body.scrollWidth <= innerWidth")

    def check_study():
        chart = page.locator('#chart')
        ranking = page.locator('#study-104')
        controls = page.locator('#compare')
        pair = page.locator('#head-to-head')
        assert chart.locator('h2').inner_text() == 'Completion vs cost and speed'
        assert '43% less per pass' in controls.locator('[data-full-finding]').inner_text()
        assert controls.locator('[data-full-finding] a').get_attribute('href') == NEON_ASTRA
        assert '66 of 104' in controls.locator('.coverage').inner_text()
        assert '37 without a process label' in controls.locator('.coverage').inner_text()
        if mobile:
            assert ranking.locator('table').bounding_box()['y'] < 650
            assert page.evaluate('document.body.scrollHeight') < 4000
            assert ranking.bounding_box()['y'] < chart.bounding_box()['y']
        assert '7 models · 104 file tasks · 728 attempts' in chart.locator('.kicker').inner_text()
        points = json.loads(chart.get_attribute('data-frontier'))
        chart_sizes = {p['tasks'] for p in points}
        assert chart_sizes == {CHART_TASKS}, f'Expected {CHART_TASKS} tasks on #chart, found {chart_sizes}'
        assert {p['id'] for p in points} == {'astra', 'neon', 'fable', 'sonnet', 'kimi', 'deepseek-flash', 'qwen-35b'}

        def check_geometry(axis):
            chart.locator(f'[data-axis={axis}][aria-pressed=true]').wait_for()
            chart.locator('.field svg rect').first.wait_for()
            plot = chart.locator('.field').evaluate("""async field => {
                await document.fonts.ready;
                await new Promise(resolve => requestAnimationFrame(resolve));
                const svg = field.querySelector('svg'), origin = svg.getBoundingClientRect();
                const rect = svg.querySelector('rect').getBBox();
                const dots = [...field.querySelectorAll('[data-point]')].map(button => {
                    const box = button.getBoundingClientRect();
                    return {id:button.dataset.point, x:box.left + box.width/2 - origin.left,
                            y:box.top + box.height/2 - origin.top};
                });
                const path = svg.querySelector('path');
                const joined = [];
                if (path) {
                    const length = path.getTotalLength(), steps = Math.ceil(length);
                    for (let i=0; i<=steps; i++) {
                        const p = path.getPointAtLength(i*length/steps);
                        const dot = dots.find(d => Math.hypot(d.x-p.x, d.y-p.y) < 1.5);
                        if (dot && joined.at(-1) !== dot.id) joined.push(dot.id);
                    }
                }
                return {xs:Object.fromEntries(dots.map(d => [d.id, d.x])),
                        left:rect.x, right:rect.x+rect.width, joined};
            }""")
            ordered = sorted(points, key=lambda p: p[axis], reverse=axis == 'time')
            xs = [plot['xs'][p['id']] for p in ordered]
            assert all(a < b for a, b in zip(xs, xs[1:])), (axis, plot)
            limit = .10 if axis == 'cost' else 30
            for p, x in zip(ordered, xs):
                assert (plot['left'] <= x <= plot['right']) == (p[axis] <= limit), (axis, p['id'], plot)
            if axis == 'cost':
                frontier = [p['id'] for i, p in enumerate(ordered)
                            if all(p['n'] > cheaper['n'] for cheaper in ordered[:i])]
                assert plot['joined'] in [frontier, frontier[::-1]], (frontier, plot)

        check_geometry('cost')
        assert chart.locator('[data-point]:visible').count() == 7
        assert chart.locator('[data-fallback]').is_hidden()
        assert chart.locator('[data-axis=cost]').get_attribute('aria-pressed') == 'true'
        assert chart.locator('[data-download]').get_attribute('href') == '/study-104.png'
        assert download('/study-104.png').startswith(b'\x89PNG')
        chart.locator('[data-axis=time]').click()
        check_geometry('time')
        speed = '/study-104-speed.png'
        assert chart.locator('[data-download]').get_attribute('href') == speed
        assert download(speed).startswith(b'\x89PNG')
        assert speed in copied(chart.locator('[data-embed-chart]'))
        chart.locator('[data-point=deepseek-flash]').click()
        link = copied(chart.locator('[data-copy]'))
        assert parse_qs(urlparse(link).query) == {'axis': ['time'], 'focus': ['deepseek-flash']}, link
        assert link.startswith(site + '/completion/104?') and link.endswith('#chart')
        visit(link[len(site):])
        assert chart.locator('[data-axis=time]').get_attribute('aria-pressed') == 'true'
        assert chart.locator('[data-point=deepseek-flash]').get_attribute('aria-pressed') == 'true'
        point = next(p for p in points if p['id'] == 'deepseek-flash')
        assert chart.locator('[data-passes]').inner_text().startswith(f"{point['n']}/{CHART_TASKS} ")
        assert chart.locator('[data-quality]').inner_text() == f"{point['met']} / {point['required']}"
        assert chart.locator('[data-speed]').inner_text() == f"{point['time']:.1f} s"
        assert abs(float(chart.locator('[data-price]').inner_text().rstrip('¢')) - 100*point['cost']) < .0051
        panels = page.locator('#study-evidence details').count()
        assert panels == STUDY_MODELS, f'Expected {STUDY_MODELS} models in the study, found {panels}'
        assert page.locator('#study-evidence tr[data-task]').count() == STUDY_MODELS * 104
        ledger = json.loads(download('/study-104.json'))['rows']
        check_csv('/study-104.csv', STUDY_MODELS, CHART_TASKS)
        assert page.inner_text('h1') == STUDY_TITLE
        assert [(r['id'], r['passed'], r['median'], r['costPerPass']) for r in ledger] == [
            (p['id'], p['n'], p['time'], p['cost']) for p in points]
        chart.locator('.selected-model').click()
        panel = page.locator('#model-deepseek-flash[open]')
        panel.wait_for()
        panel.locator('[data-failures-only]').check()
        failures = 104 - int(panel.locator('[data-passed]').inner_text().split('/')[0])
        assert panel.locator('tr[data-task]:visible').count() == failures
        assert not panel.locator('tr[data-status=pass]:visible').count()
        panel.locator('[data-failures-only]').uncheck()
        panel.locator('[data-task-search]').fill('address-standardize')
        assert panel.locator('tr[data-task]:visible a').get_attribute('href') == '/tasks/address-standardize'
        assert download('/study-104/deepseek-flash.png').startswith(b'\x89PNG')

        visit('/#study-104')
        assert '4 of 7' in page.locator('#examples a[href="/tasks/payments-match-v2#study-104"]').inner_text()
        for item in page.locator('#examples .tasks a').all():
            task = item.get_attribute('href').split('/')[-1].split('#')[0]
            results = [a for row in ledger for a in row['attempts'] if a['task'] == task]
            assert len(results) == len(ledger)
            assert f"{sum(a['passed'] for a in results)} of 7" in item.inner_text()
        for which in ('astra', 'sonnet'):
            chart.locator(f'[data-point={which}]').wait_for()
        chart.locator('[data-point=astra]').click()
        if not mobile:
            chart.locator('[data-point=sonnet]').hover()
            assert 'Sonnet' in chart.locator('.selected-model').inner_text()
        assert parse_qs(urlparse(copied(chart.locator('[data-copy]'))).query) == {'focus':['astra']}
        assert 'Astra' in chart.locator('.selected-model').inner_text()
        chart.locator('[data-point=astra]').press("Enter")
        assert 'focus' not in parse_qs(urlparse(page.url).query)
        for key, value in [('min-completion','90'),('max-cost','15'),('max-time','12')]:
            chart.locator(f'[data-{key}]').fill(value)
        assert chart.locator('[data-matches-list]').inner_text() == 'GPT-6.3 Astra'
        chart.locator('[data-max-time]').fill('0')
        assert 'No matches' in chart.locator('[data-matches-list]').inner_text()
        chart.locator('[data-max-time]').fill('12')
        chart.locator('[data-point=astra]').press('Enter')
        link = copied(chart.locator('[data-copy]'))
        assert parse_qs(urlparse(link).query) == {'focus':['astra'], 'minCompletion':['90'], 'maxCost':['15'], 'maxTime':['12']}
        visit(link[len(site):])
        assert chart.locator('[data-point=astra]').get_attribute('aria-pressed') == 'true'
        assert chart.locator('[data-matches-list]').inner_text() == 'GPT-6.3 Astra'
        chart.locator('[data-reset-targets]').click()
        assert chart.locator('[data-matches-list]').inner_text() == 'Claude Sonnet 5.5'
        assert parse_qs(urlparse(page.url).query) == {'focus':['astra']}
        visit('/#study-104')
        assert ranking.locator('tbody tr:visible').count() == STUDY_MODELS
        passed = ranking.locator('td[data-count]').all_text_contents()
        assert passed == [f"{r['passed']}/104" for r in ledger]
        assert ranking.locator('tbody td:first-child').all_text_contents() == [str(r['rank']) for r in ledger]
        ranking.locator('[data-order=median]').click()
        times = [float(v.split()[0]) for v in ranking.locator('tbody td:nth-child(5)').all_text_contents()]
        assert times == sorted(times)
        ranking.locator('[data-order=cost]').click()
        def check_order():
            visible = ranking.locator('tbody tr:visible')
            ordered = visible.evaluate_all("nodes => nodes.map(e => e.dataset.model)")
            rows = check_csv(ranking.locator('[data-download=csv]').get_attribute('href'), len(ordered),
                             int(visible.first.locator('td[data-count]').inner_text().split('/')[1]))
            assert list(dict.fromkeys(r['model_id'] for r in rows)) == [
                next(m['model'] for m in ledger if m['id']==model) for model in ordered]
            return ordered
        assert check_order()[0] == 'qwen-35b'
        ranking.locator('[data-order=cost]').click()
        assert check_order()[-1] == 'qwen-35b'
        ranking.locator('[data-order=cost]').click()
        if mobile:
            controls.locator('[data-study-category]').select_option('accounting')
        else:
            controls.locator('[data-process=accounting]').click()
        controls.locator('[data-open]').check()
        visible = ranking.locator('tbody tr:visible')
        assert visible.count() == 3
        assert all(v.endswith('/30') for v in visible.locator('td[data-count]').all_text_contents())
        prices = [float(v[1:]) for v in visible.locator('td:last-child').all_text_contents()]
        assert prices == sorted(prices)
        assert '30 file tasks' in chart.locator('.kicker').inner_text()
        assert '30 tasks' in pair.locator('[data-pair-scope]').inner_text()
        assert pair.locator('.matrix a').count() == 30
        assert pair.locator('select').first.locator('option').count() == 3
        assert pair.locator('select').last.locator('option').count() == 3
        assert all('/30 passed' in t for t in pair.locator('.summary').all_inner_texts())
        assert '90 attempts' in page.locator('#examples [data-attempts]').inner_text()
        assert controls.locator('[data-full-finding]').is_hidden()
        assert len(check_order()) == 3
        for selector in ('#head-to-head [data-pair-png]', '#chart [data-download]'):
            with page.expect_download() as event:
                page.locator(selector+'[href]').click()
            assert 'accounting-open' in event.value.suggested_filename
            assert event.value.path().read_bytes().startswith(b'\x89PNG')
        assert 'data:image/png' in copied(chart.locator('[data-embed-chart]'))
        asset = '/study-104/order/cost/accounting-open'
        attempts = check_csv(asset + '.csv', 3, 30)
        assert {a['process'] for a in attempts} == {'Accounting'}
        assert download(asset + '.png').startswith(b'\x89PNG')
        assert asset + '.png' in copied(ranking.locator('[data-embed-chart]'))
        link = copied(ranking.locator('[data-study-share]'))
        assert link.startswith(site + '/completion/104?') and link.endswith('#study-104')
        assert parse_qs(urlparse(link).query) == {'process': ['accounting'], 'weights': ['open'], 'order': ['cost']}
        visit(link[len(site):])
        assert controls.locator('[data-open]').is_checked() and visible.count() == 3
        assert ranking.locator('[aria-sort=ascending] button').get_attribute('data-order') == 'cost'
        assert ranking.locator('[data-download=csv]').get_attribute('href') == asset + '.csv'
        controls.locator('[data-study-category]' if mobile else '[data-file-category]').select_option('reports')
        assert all(v.endswith('/1') for v in visible.locator('td[data-count]').all_text_contents())
        assert 'one task' in ranking.locator('.scope').inner_text()
        assert check_order()[-1] == 'qwen-35b'
        assert chart.locator('[data-without=qwen-35b]').is_visible()
        assert pair.locator('.matrix a').count() == 1
        assert page.locator('#study-evidence details:visible').count() == 3
        ranking.locator('tr[data-model=kimi] a').click()
        panel = page.locator('#model-kimi[open]')
        panel.wait_for()
        assert panel.locator('tr[data-task]:visible').count() == 1
        assert panel.locator('[data-passed]').inner_text().endswith('/1')
        return ledger

    def check_neon_astra():
        page.wait_for_url('**' + NEON_ASTRA)
        article = page.locator('article')
        assert ' '.join(article.locator('h1').inner_text().split()) == (
            'Gemini 4 Neon vs GPT-6.3 Astra What did four extra successful tasks cost?')
        assert 'passed. Those tasks' in article.locator('#spend > p').inner_text()
        assert article.locator('tr[data-task]:visible').count() == 8
        assert page.evaluate('document.body.scrollWidth <= innerWidth'), width
        asset = NEON_ASTRA.replace('/vs/', '/matchups/')
        assert download(asset + '-chart.png').startswith(b'\x89PNG')
        assert download(asset + '.png').startswith(b'\x89PNG')
        embed = copied(article.locator('[data-embed-chart]'))
        assert NEON_ASTRA in embed and asset + '-chart.png' in embed
        article.locator('[data-copy-page]').click()
        article.get_by_text('Link copied', exact=True).wait_for()
        assert page.evaluate('navigator.clipboard.readText()') == site + NEON_ASTRA

        rows = list(csv.DictReader(io.StringIO(download(asset + '.csv').decode())))
        assert len(rows) == len({r['task'] for r in rows}) == CHART_TASKS
        gap = sum(Decimal(r['neon_reported_usd']) - Decimal(r['astra_reported_usd']) for r in rows)
        counts = {key: sum(r['outcome'] == key for r in rows) for key in ('both', 'neon', 'astra', 'neither')}
        assert counts == {'both': 93, 'neon': 6, 'astra': 2, 'neither': 3}
        assert f'${gap:.2f}' in article.locator('.lead').inner_text()
        assert f"${gap / (counts['neon'] - counts['astra']):.2f}" in article.locator('.math summary').inner_text()
        article.locator('.math summary').click()
        assert f'${gap:.6f}' in article.locator('.math p').inner_text()
        for model in ('neon', 'astra'):
            summary = article.locator(f'[data-model="{model}"]')
            assert summary.locator('a').get_attribute('href') == '/models/study/' + model
            assert summary.locator('dd').first.text_content() == f"{counts['both'] + counts[model]}/{CHART_TASKS}"
        for key in counts:
            article.locator(f'.costs a[href="#{key}"]').click()
            tasks = article.locator(f'details#{key}[open] tr[data-task]')
            tasks.first.wait_for()
            assert set(tasks.evaluate_all('ts => ts.map(t => t.dataset.task)')) == {
                r['task'] for r in rows if r['outcome'] == key}
        assert page.evaluate('document.body.scrollWidth <= innerWidth'), width
        article.locator('tr[data-task="shopify-product-import"] a').click()
        page.wait_for_url('**/tasks/shopify-product-import#study-104')
        assert page.is_visible('#study-104')

        visit('/research')
        assert page.is_visible(f'article a[href="{NEON_ASTRA}"]')
        page.keyboard.press('Control+k')
        for query in ('Gemini vs Astra', 'Neon vs GPT 6.3', 'Gemini 4 Neon vs GPT-6.3 Astra'):
            page.fill('#site-query', query)
            page.locator(f'#site-matches a:first-child[href="{NEON_ASTRA}"]').wait_for()
        page.keyboard.press('Enter')
        page.wait_for_url('**' + NEON_ASTRA)

    def check_pairs_and_cases():
        visit('/#head-to-head')
        pair = page.locator('#head-to-head')
        article_link = pair.locator('[data-neon-astra]')
        assert article_link.get_attribute('href') == NEON_ASTRA and article_link.is_visible()
        assert [s.input_value() for s in pair.locator('select').all()] == ['neon', 'astra']
        assert page.is_visible(f'main a[href="{NEON_ASTRA}"]:visible')
        assert pair.locator('.matrix a').count() == 104
        assert pair.locator('[data-group] strong').all_text_contents() == ['6','93','2','3']
        pair.locator('[data-group="0"]').click()
        assert pair.locator('#paired-list a').count() == 6
        pair.locator('select').first.select_option('deepseek-flash')
        pair.locator('select').last.select_option('sonnet')
        assert pair.locator('[data-group] strong').all_text_contents() == ['18','67','18','1']
        page.reload()
        assert [s.input_value() for s in pair.locator('select').all()] == ['deepseek-flash','sonnet']
        pair.locator('[data-group="0"]').click()
        assert pair.locator('#paired-list a').count() == 18
        pair.locator('select').first.select_option('neon')
        pair.locator('select').last.select_option('astra')
        assert article_link.is_visible()
        assert sum(map(int, pair.locator('strong').all_text_contents())) == 104
        assert pair.locator('#paired-list').is_hidden()
        shared = copied(pair.locator('[data-share-pair]'))
        assert shared == site + '/completion/104?pair=neon-vs-astra#head-to-head'
        visit(shared[len(site):])
        assert pair.locator('select').first.input_value() == 'neon'
        assert pair.locator('select').last.input_value() == 'astra'
        assert article_link.is_visible()
        pair.locator('select').first.select_option('sonnet')
        assert article_link.is_hidden()
        pair.locator('select').last.select_option('neon')
        pair.locator('select').first.select_option('astra')
        assert article_link.is_visible()
        assert pair.locator('[data-pair-png]').get_attribute('href') == '/study-104/pairs/astra-vs-neon.png'
        assert download('/study-104/pairs/astra-vs-neon.png').startswith(b'\x89PNG')
        article_link.click()
        check_neon_astra()
        header = page.locator('header.site-head')
        if mobile:
            header.locator('summary[aria-label="Navigation"]').click()
        library = header.locator('a[href="/cases"]:visible')
        assert library.inner_text() == 'Case library'
        library.click()
        page.wait_for_url('**/cases')
        assert page.inner_text('h1') == 'Case library'
        assert '7,978 synthetic evaluation cases' in page.inner_text('.catalogue header')
        assert page.locator('footer a[href="/cases"]').inner_text() == 'Case library'
        assert page.locator('[data-sample]').count() == 7
        assert page.locator('tr[data-case]').count() == 20
        records = list(csv.DictReader(io.StringIO(download('/case-index.csv').decode())))
        assert len(records) == len({r['case_id'] for r in records}) == 7978
        assert {r['split'] for r in records} == {'evaluation'}
        assert len({r['workflow'] for r in records}) == 122
        assert page.locator('#case-split').count() == 0
        assert page.locator('.coverage tfoot td').all_text_contents() == ['122', '7,978']
        with page.expect_download() as event:
            page.locator('#case-export').click()
        assert list(csv.DictReader(io.StringIO(event.value.path().read_text()))) == records
        page.select_option('#case-process', 'accounting')
        assert '1,143' in page.locator('#case-count').inner_text()
        page.locator('[data-next]').first.click()
        assert page.locator('#case-page').input_value() == '2'
        with page.expect_download() as event:
            page.locator('#case-export').click()
        data = list(csv.DictReader(io.StringIO(event.value.path().read_text())))
        assert data == [r for r in records if r['domain'] == 'Accounting']
        page.locator('#case-reset').click()
        assert page.locator('#case-count').inner_text() == '1–20 of 7,978 cases'
        page.fill('#case-search', records[-1]['case_id'])
        assert page.locator('tr[data-case]').count() == 1
        assert page.locator('tr[data-case]').get_attribute('data-case') == records[-1]['case_id']
        page.locator('#case-reset').click()
        sample = page.locator('[data-sample]').first
        sample.locator('summary').click()
        assert sample.locator('blockquote').is_visible()
        assert download(sample.locator('a[download]').get_attribute('href')).startswith(b'PK')
        sample_id = sample.get_attribute('data-sample')
        assert sample_id not in {r['case_id'] for r in records}
        visit(f'/cases?q={sample_id}#cases')
        assert sample.locator('blockquote').is_visible()
        assert page.locator('#case-count').inner_text() == '1–20 of 7,978 cases'
        assert page.evaluate("document.body.scrollWidth <= innerWidth")

    visit("/")
    assert page.inner_text('h1') == STUDY_TITLE
    profile = 'a[href="https://x.com/businessevals"]'
    assert page.locator(f'header.site-head {profile}').is_visible()
    assert '@businessevals' in page.locator(f'footer.site-foot {profile}').inner_text()
    assert not page.locator('#compare .scores, #completion, #limits').count()
    records = check_study()
    check_pairs_and_cases()
    check_study_routes(records)
    check_groups(records)
    check_costs(records)
    assert not errors, errors
    context.close()
    print(f"Passed comparison checks at {width}px")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", nargs="?", default="http://127.0.0.1:4321")
    site = parser.parse_args().site.rstrip("/")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in (1440, 390):
            check(browser, site, width)
        page = browser.new_page(java_script_enabled=False, viewport={"width": 390, "height": 890})
        for route in ['/', '/completion/104']:
            page.goto(site + route)
            assert page.evaluate("document.body.scrollWidth <= innerWidth")
            fallback = page.locator('#chart [data-fallback] img')
            assert fallback.is_visible() and fallback.evaluate("img => img.naturalWidth > 0")
            assert page.locator('#chart .interactive').is_hidden()
            assert page.locator('#study-104 tbody tr:visible').count() == STUDY_MODELS
            assert page.locator('#compare .controls').is_hidden()
            assert 'Enable JavaScript' in page.inner_text('#compare')
        page.locator('#model-astra summary').click()
        assert page.locator('#model-astra tr[data-task]:visible').count() == 104
        assert page.locator('#model-astra .controls').is_hidden()
        page.goto(site + NEON_ASTRA)
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        assert page.locator('article tr[data-task]').count() == CHART_TASKS
        assert page.locator('article tr[data-task]:visible').count() == 8
        page.locator('#both summary').click()
        assert page.locator('#both tr[data-task]:visible').count() == 93
        assert page.locator('article a[download]').first.is_visible()
        page.goto(site + '/compare/inventory')
        assert page.locator('tr[data-group-model]:visible').count() == STUDY_MODELS
        assert page.is_visible('a[href="/study-104/views/inventory.png"]')
        for route in ('/pricing', '/cost-calculator'):
            page.goto(site + route)
            assert page.locator('[data-cost-model]:visible').count() == STUDY_MODELS
            assert page.locator('#successes').is_hidden()
            assert page.get_attribute('[data-cost-csv]', 'href') == '/study-104.csv'
            assert page.evaluate('document.body.scrollWidth <= innerWidth')
        browser.close()
        print("Passed static comparison checks with JavaScript disabled")
