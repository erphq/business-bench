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

    visit("/")
    assert page.locator(".scores tbody tr").count() == 5
    assert page.locator("[data-metric=cost] .column").count() == 2
    if mobile:
        page.click("button[data-show=cost]")
        assert page.is_visible("[data-metric=cost]")
    page.click(".metric:visible .expand")
    assert page.is_visible("dialog")
    page.keyboard.press("Escape")
    assert not page.is_visible("dialog")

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
        page.goto(site + "/compare/inventory")
        assert page.locator(".metric:visible").count() == 3
        assert page.get_attribute("#download-chart", "href") == "/charts/inventory-all.png"
        browser.close()
        print("Passed static comparison checks with JavaScript disabled")
