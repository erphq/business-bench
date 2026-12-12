"""Run browser acceptance checks against a local build or the public leaderboard.

Requires the Python playwright package and its Chromium browser.
"""
import argparse
import csv
import io
from urllib.parse import urlparse, parse_qs

from playwright.sync_api import sync_playwright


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

    def check_csv(path, models, limit=None, tasks=8):
        with page.expect_download() as event:
            page.locator(f'a[download][href="{path}"]').first.click()
        attempts = list(csv.DictReader(io.StringIO(event.value.path().read_text())))
        assert len(attempts) == models * tasks
        if limit:
            assert {row['max_tokens_requested'] for row in attempts} == {str(limit)}
            assert len({row['model_id'] for row in attempts}) == models
            assert len({row['task'] for row in attempts}) == tasks
            assert all(float(row['reported_usd']) >= 0 for row in attempts)
        else:
            assert all(row['cost_usd'] == '' for row in attempts)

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
