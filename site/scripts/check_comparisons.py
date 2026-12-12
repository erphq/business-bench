"""Run browser acceptance checks against a local build or the public leaderboard.

Requires the Python playwright package and its Chromium browser.
"""
import argparse
import csv
import io
import json
from decimal import Decimal
from urllib.parse import urlparse, parse_qs

from playwright.sync_api import sync_playwright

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

    def cells(column):
        return [cell.strip() for cell in page.locator(
            f".scores tbody tr td:nth-child({column})").all_inner_texts()]

    board = page.locator('#completion')

    def check_board(count, neon, asset):
        assert board.locator('tbody tr').count() == count
        assert board.get_attribute('data-limit') == ('32768' if asset == 'extended' else '8192')
        assert board.locator('[data-cutoffs]').inner_text() == ('2 of 56' if asset == 'extended' else '70 of 184')
        assert board.locator('[data-cell=neon] td:nth-child(4)').text_content() == neon
        assert board.locator('a.primary').get_attribute('href').endswith(f'/{asset}.png')
        assert board.locator('a[download]').first.get_attribute('href').endswith(f'/{asset}.csv')
        passed = [int(v.split('/')[0]) for v in board.locator('tbody tr td:nth-child(4)').all_text_contents()]
        assert passed == sorted(passed, reverse=True)
        assert board.locator('tbody tr td:first-child').all_inner_texts() == [str(passed.index(v)+1) for v in passed]
        for name in ['GPT-6.3 Astra','Gemini 4 Neon','Claude Fable 5.2','Kimi K3.1 Pro']:
            assert name in board.inner_text()
        assert board.locator('.segments').first.evaluate(
            "el => el.getBoundingClientRect().right <= el.closest('td').getBoundingClientRect().right")

    def download(path):
        with page.expect_download() as event:
            page.locator(f'a[download][href="{path}"]').first.click()
        return event.value.path().read_bytes()

    def check_csv(path, models, limit=None, tasks=8):
        attempts = list(csv.DictReader(io.StringIO(download(path).decode())))
        assert len(attempts) == models * tasks
        if limit:
            field = 'requested_limit' if path.startswith('/study-104') else 'max_tokens_requested'
            assert {row[field] for row in attempts} == {str(limit)}
            assert len({row['model_id'] for row in attempts}) == models
            assert len({row['task'] for row in attempts}) == tasks
            assert all(float(row['reported_usd']) >= 0 for row in attempts)
        else:
            assert all(row['cost_usd'] == '' for row in attempts)
        return attempts

    def copied(button):
        button.click()
        button.get_by_text('Copied', exact=True).wait_for()
        return page.evaluate('navigator.clipboard.readText()')

    def check_study_routes():
        records = json.loads(download('/study-104.json'))['rows']
        visit('/analysis')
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
        visit('/tasks/refund-apology-letter#study-104')
        assert page.is_visible('[data-grader-note]')
        for r in records:
            attempt = next(a for a in r['attempts'] if a['task'] == 'refund-apology-letter')
            assert page.get_attribute(f'tr[data-study-model="{r["id"]}"]', 'data-status') == attempt['status']
        visit('/compare/accounting')
        assert page.locator('tr[data-group-model]').count() == STUDY_MODELS
        visit('/compare/manufacturing')
        assert page.is_visible('[data-uncovered]')
        assert not page.locator('tr[data-group-model]').count()
        for path in ('/pricing', '/cost-calculator'):
            visit(path)
            page.fill('#successes', '0')
            assert page.is_disabled('[data-share-budget]')
            assert page.locator('[data-project]').all_inner_texts() == ['—'] * STUDY_MODELS
            page.fill('#successes', '457')
            page.click('[data-share-budget]')
            page.get_by_text('Estimate copied', exact=True).wait_for()
            link = page.evaluate('navigator.clipboard.readText()')
            assert link == site + path + '?passes=457#measured', link
            page.goto(link)
            assert page.input_value('#successes') == '457'
            for r in records:
                cost = sum(a['reported_usd'] for a in r['attempts']) * 457 / r['passed']
                assert page.inner_text(f'[data-cost-model="{r["id"]}"] [data-project]') == f'${cost:,.2f}'

    def check_study():
        chart = page.locator('#chart')
        ranking = page.locator('#study-104')
        assert chart.locator('h2').inner_text() == 'AI performance across business processes'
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
        chart.locator('[data-point=deepseek-flash]').click()
        speed = '/study-104-speed.png'
        assert chart.locator('[data-download]').get_attribute('href') == speed
        assert download(speed).startswith(b'\x89PNG')
        assert speed in copied(chart.locator('[data-embed-chart]'))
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
        check_csv('/study-104.csv', STUDY_MODELS, 32768, 104)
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
        assert ranking.locator('tbody tr:visible').count() == STUDY_MODELS
        passed = ranking.locator('td[data-count]').all_text_contents()
        assert passed == [f"{r['passed']}/104" for r in ledger]
        assert ranking.locator('tbody td:first-child').all_text_contents() == [str(r['rank']) for r in ledger]
        ranking.locator('[data-order=median]').click()
        times = [float(v.split()[0]) for v in ranking.locator('tbody td:nth-child(5)').all_text_contents()]
        assert times == sorted(times)
        ranking.locator('[data-order=cost]').click()
        if mobile:
            ranking.locator('[data-study-category]').select_option('accounting')
        else:
            ranking.locator('[data-process=accounting]').click()
        ranking.locator('[data-open]').check()
        visible = ranking.locator('tbody tr:visible')
        assert visible.count() == 3
        assert all(v.endswith('/30') for v in visible.locator('td[data-count]').all_text_contents())
        prices = [float(v[1:]) for v in visible.locator('td:last-child').all_text_contents()]
        assert prices == sorted(prices)
        asset = '/study-104/views/accounting-open'
        attempts = check_csv(asset + '.csv', 3, 32768, 30)
        assert {a['process'] for a in attempts} == {'Accounting'}
        assert download(asset + '.png').startswith(b'\x89PNG')
        assert asset + '.png' in copied(ranking.locator('[data-embed-chart]'))
        link = copied(ranking.locator('[data-study-share]'))
        assert link.startswith(site + '/completion/104?') and link.endswith('#study-104')
        assert parse_qs(urlparse(link).query) == {'process': ['accounting'], 'weights': ['open'], 'order': ['cost']}
        visit(link[len(site):])
        assert ranking.locator('[data-open]').is_checked() and visible.count() == 3
        assert ranking.locator('[aria-sort=ascending] button').get_attribute('data-order') == 'cost'
        assert ranking.locator('[data-download=csv]').get_attribute('href') == asset + '.csv'
        ranking.locator('[data-study-category]' if mobile else '[data-file-category]').select_option('reports')
        assert all(v.endswith('/1') for v in visible.locator('td[data-count]').all_text_contents())
        assert 'one task' in ranking.locator('.scope').inner_text()
        ranking.locator('a[href="/completion/104#model-kimi"]').click()
        page.locator('#model-kimi[open]').wait_for()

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
        assert article_link.get_attribute('href') == NEON_ASTRA and article_link.is_hidden()
        assert page.is_visible(f'main a[href="{NEON_ASTRA}"]:visible')
        assert pair.locator('.matrix a').count() == 104
        assert pair.locator('strong').all_text_contents() == ['18', '67', '18', '1']
        pair.locator('[data-group="0"]').click()
        assert pair.locator('#paired-list a').count() == 18
        pair.locator('select').first.select_option('neon')
        pair.locator('select').last.select_option('astra')
        assert article_link.is_visible()
        assert sum(map(int, pair.locator('strong').all_text_contents())) == 104
        assert pair.locator('#paired-list').is_hidden()
        assert download('/study-104/pairs/astra-vs-neon.png').startswith(b'\x89PNG')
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

    def check_filters(count, prefix, limit):
        board.locator('button[data-order=cost]').click()
        priced = [float(t[1:]) for t in board.locator('tbody tr td:last-child').all_inner_texts() if t.startswith('$')]
        assert priced and priced == sorted(priced)
        board.locator('button[data-group="1"]').click()
        assert all(t.endswith('/4') for t in board.locator('tbody tr td:nth-child(4)').all_text_contents())
        board.locator('input[data-open]').check()
        visible = board.locator('tbody tr:visible').count()
        assert 0 < visible < count
        assert board.locator('[data-cutoffs]').inner_text().endswith(f' of {visible*4}')
        for tab in board.locator('a[data-study]').all():
            assert parse_qs(urlparse(tab.get_attribute("href")).query) == {'study':['accounting-open'], 'by':['cost']}
        asset = f'/studies/{prefix}accounting-open'
        assert board.locator('a.primary').get_attribute('href') == asset + '.png'
        assert board.locator('a[download]').first.get_attribute('href') == asset + '.csv'
        check_csv(asset + '.csv', visible, limit, tasks=4)
        with page.expect_download() as event:
            board.locator('a.primary').click()
        assert event.value.path().read_bytes().startswith(b"\x89PNG")
        board.locator('[data-embed-chart]').click()
        board.get_by_text('Copied', exact=True).wait_for()
        embed = page.evaluate('navigator.clipboard.readText()')
        assert asset + '.png' in embed
        assert board.get_attribute('data-path') + '?study=accounting-open' in embed
        board.locator('[data-copy-page]').click()
        board.get_by_text('Link copied', exact=True).wait_for()
        link = page.evaluate('navigator.clipboard.readText()')
        assert parse_qs(urlparse(link).query) == {'study':['accounting-open'], 'by':['cost']}, link
        assert urlparse(link).fragment == 'completion'
        page.goto(link)
        page.reload()
        assert board.locator('input[data-open]').is_checked()
        assert board.locator('button[aria-pressed=true]').inner_text().startswith('Accounting')
        assert board.locator('[aria-sort=ascending] button').get_attribute('data-order') == 'cost'
        assert board.locator('a.primary').get_attribute('href') == asset + '.png'
        board.locator('input[data-open]').uncheck()
        board.locator('button[data-group="0"]').click()

    def check_model(route, anchor, chart, count):
        target = f'{route}#{anchor}'
        board.locator(f'a[href="{target}"]').click()
        page.wait_for_url('**' + target)
        panel = page.locator(f'#{anchor}[open]')
        panel.wait_for()
        panel.locator('[data-share-model]').click()
        panel.get_by_text('Link copied', exact=True).wait_for()
        assert page.evaluate('navigator.clipboard.readText()').endswith(target)
        assert panel.locator('a[download]').get_attribute('href') == chart
        assert panel.locator('tbody tr').count() == 8
        assert page.locator('#api-evidence details').count() == count

    visit("/")
    assert page.inner_text('h1') == "Business Bench"
    assert 'tests AI agents on everyday business work' in page.inner_text('.introduction .lede')
    check_study()
    check_pairs_and_cases()
    check_study_routes()
    visit('/completion')
    check_board(7, '7/8', 'extended')
    check_filters(7, 'extended-', 32768)
    check_model('/completion', 'extended-astra', '/extended/astra.png', 7)
    check_board(7, '7/8', 'extended')
    assert page.locator('#limits tbody').count() > 0
    assert page.locator('#cli tbody tr td:first-child').all_inner_texts() == ["1","1","3"]
    assert page.locator('.breakdown tbody tr').count() == 8
    assert page.locator('.breakdown td strong.passed').count() == 17
    check_csv('/extended.csv', 7, 32768)
    check_csv('/completion.csv', 3)

    board.locator('a[href="/completion/8192"]').click()
    page.wait_for_url('**/completion/8192')
    check_board(23, '1/8', 'frontier')
    check_csv('/frontier.csv', 23, 8192)
    check_filters(23, '', 8192)
    check_model('/completion/8192', 'api-neon', '/frontier/neon.png', 23)
    page.goto(site + '/completion#api-neon', wait_until='commit')
    page.wait_for_url('**/completion/8192#api-neon')
    page.locator('#api-neon[open]').wait_for()
    check_board(23, '1/8', 'frontier')

    visit('/research')
    assert page.locator('.evidence .row').count() == 3 and page.locator('.difficulty a').count() == 8
    assert page.locator('a[href="/completion#extended-neon"]').count()
    assert page.locator('a[href="/completion/8192#api-neon"]').count()
    visit("/")
    assert page.locator(".scores tbody tr").count() == 5
    assert page.locator("[data-metric=cost] .column").count() == 2
    if mobile:
        page.click("button[data-show=cost]")
        assert page.is_visible("[data-metric=cost]")
    page.click(".metric:visible .expand")
    assert page.is_visible("#compare dialog")
    page.keyboard.press("Escape")
    assert not page.is_visible("#compare dialog")

    page.click("button[data-sort=cost]")
    assert cells(7) == ["$0.0393", "$0.3906", "—", "—", "—"]
    assert cells(1) == ["1", "2", "—", "—", "—"]
    page.click("button[data-sort=cost]")
    assert cells(7) == ["$0.3906", "$0.0393", "—", "—", "—"]
    page.click("button[data-sort=seconds]")
    assert cells(6) == ["78.3 s", "89.1 s", "114.8 s", "124.9 s", "135.2 s"]
    page.click('.key a[href*="gpt-6-sol"]')
    page.wait_for_url("**/compare/all/gpt-6-sol*")
    assert cells(6)[0] == "78.3 s"
    assert "No cost estimate" in page.inner_text(".spotlight")
    if mobile:
        assert page.is_visible("[data-metric=cost]")
        page.click("details.mobile summary")
        page.click('details.mobile a[href*="accounting"]')
    else:
        page.click('.cases a[href*="accounting"]')
    page.wait_for_url("**/compare/accounting/gpt-6-sol*")
    assert page.locator("#included-tasks + p + ul li").count() == 50
    preview = page.get_attribute('[property="og:image"]', "content")
    assert preview == "https://businessbench.org/previews/accounting-gpt-6-sol.png"
    page.click("#share-link")
    page.get_by_text("Link copied").wait_for()
    shared = page.evaluate("navigator.clipboard.readText()")
    assert shared == page.url
    assert parse_qs(urlparse(shared).query)["sort"] == ["seconds"]
    for selector, extension in [("#download-chart", "png"), ("a.csv", "csv")]:
        with page.expect_download() as event:
            page.click(selector)
        data = event.value.path().read_bytes()
        if extension == "png":
            assert data.startswith(b"\x89PNG")
            assert event.value.suggested_filename == "business-bench-accounting-gpt-6-sol.png"
        else:
            rows = list(csv.DictReader(io.StringIO(data.decode())))
            assert len(rows) == 5 and sum(r["mean_estimated_usd"] == "" for r in rows) == 3
    page.click(".categories summary")
    page.click('.categories a[href*="drafting"]')
    page.wait_for_url("**/compare/drafting/gpt-6-sol*")
    visit("/compare/manufacturing")
    assert cells(1) == ["1", "1", "1", "1", "5"]
    assert page.is_visible(".warning")
    visit("/compare/erp")
    assert cells(1) == ["1", "1"]
    page.click(".poster summary")
    page.locator(".poster img").scroll_into_view_if_needed()
    page.wait_for_function("document.querySelector('.poster img').naturalWidth === 2120")
    visit("/models")
    assert page.locator('#coverage a[href="/completion#extended-neon"]').text_content() == '7/8'
    assert page.locator('#coverage a[href="/completion/8192#api-neon"]').text_content() == '1/8'
    page.keyboard.press("Control+k")
    page.fill("#site-query", "gpt6 sol")
    page.locator("#site-matches a").first.wait_for()
    page.keyboard.press("Enter")
    page.wait_for_url("**/models/gpt-6-sol")
    assert page.inner_text("h1") == "GPT-6 sol"
    page.click('a[href="/vs/gpt-6-sol-vs-deepseek-v4-1-flash"]')
    page.click('[data-key=seconds]')
    assert page.get_attribute("#breakdowns", "data-view") == "seconds"
    page.click("[data-copy-page]")
    page.get_by_text("Link copied").wait_for()
    assert page.evaluate("navigator.clipboard.readText()").endswith("?metric=seconds")
    visit("/tasks?process=accounting")
    page.get_by_text("50 of 216 tasks", exact=True).wait_for()
    visit("/pricing")
    assert page.locator(".cost-grid tbody tr").count() == 23
    assert page.locator(".cost-grid tbody tr").first.locator("output").all_inner_texts() == ["$78.17", "$306.69"]
    page.select_option("form select", "finance")
    assert page.locator(".cost-grid output").first.inner_text() == "$98.13"
    page.fill("form input", "1000")
    page.click("[data-copy-page]")
    page.get_by_text("Link copied").wait_for()
    link = page.evaluate("navigator.clipboard.readText()")
    assert parse_qs(urlparse(link).query) == {"group":["finance"], "volume":["1000"]}
    page.goto(link)
    assert page.input_value("form input") == "1000"
    page.click("[data-embed-chart]")
    page.get_by_text("Copied", exact=True).wait_for()
    embed = page.evaluate("navigator.clipboard.readText()")
    assert 'src="https://businessbench.org/process-costs.png"' in embed
    assert 'href="https://businessbench.org/pricing"' in embed
    page.fill("form input", "-1")
    assert page.locator(".cost-grid output").first.inner_text() == "—"
    assert page.is_disabled("[data-copy-page]")
    visit("/cost-calculator")
    assert page.locator("[data-per-pass]").all_inner_texts() == ["$0.0435", "$0.4633"]
    assert page.locator("output").all_inner_texts() == ["$39.32", "$390.60"]
    page.select_option("form select", "accounting")
    page.click("button[data-count='10000']")
    assert page.locator("output").first.inner_text() == "$401.59"
    page.click("[data-copy-page]")
    page.get_by_text("Link copied").wait_for()
    link = page.evaluate("navigator.clipboard.readText()")
    assert parse_qs(urlparse(link).query) == {"group":["accounting"], "volume":["10000"]}
    page.goto(link)
    assert page.input_value("form input") == "10000"
    page.fill("form input", "0")
    assert page.locator("output").all_inner_texts() == ["—", "—"]
    assert page.is_visible("#volume-error")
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
            assert page.locator('#study-104 .controls').is_hidden()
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
        for route, anchor, count in [('/completion', 'extended-neon', 7), ('/completion/8192', 'api-neon', 23)]:
            page.goto(f'{site}{route}#{anchor}')
            assert page.locator('#completion tbody tr').count() == count
            assert page.locator('#completion .controls').is_hidden()
            page.locator(f'#{anchor} summary').click()
            assert page.locator(f'#{anchor} table').is_visible()
        page.goto(site + "/compare/inventory")
        assert page.locator(".metric:visible").count() == 3
        assert page.get_attribute("#download-chart", "href") == "/charts/inventory-all.png"
        browser.close()
        print("Passed static comparison checks with JavaScript disabled")
