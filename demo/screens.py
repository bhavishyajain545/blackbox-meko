"""Take the screenshots used in the README and the deck from the running app.

    python demo/screens.py [url]        default http://127.0.0.1:8765
"""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent.parent / "docs" / "img"
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1500, "height": 940}, device_scale_factor=1.5)
        page.goto(URL)
        page.get_by_test_id("incident-row").filter(has_text="INC-204").first.click()
        page.get_by_test_id("step-outcome").wait_for(timeout=120_000)
        page.get_by_test_id("step-triage").locator("[data-testid=retrieval][data-used=true]").first.click()
        page.wait_for_timeout(600)
        page.screenshot(path=str(OUT / "timeline.png"))
        page.get_by_test_id("step-reviewer").evaluate("el => el.scrollIntoView({block: 'start'})")
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "review.png"))
        page.get_by_test_id("tab-explain").click()
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "explain.png"))
        page.get_by_test_id("tab-report").click()
        page.get_by_test_id("report").get_by_role("heading", name="Audit report").wait_for()
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "report.png"))
        interrupted = page.get_by_test_id("incident-row").filter(has_text="Interrupted")
        if interrupted.count():
            interrupted.first.click()
            page.get_by_test_id("interrupted").wait_for(timeout=60_000)
            page.get_by_test_id("interrupted").evaluate("el => el.scrollIntoView({block: 'center'})")
            page.wait_for_timeout(400)
            page.screenshot(path=str(OUT / "resume.png"))
        page.get_by_test_id("nav-bench").click()
        page.get_by_test_id("bench-table").wait_for()
        page.wait_for_timeout(1500)
        page.screenshot(path=str(OUT / "bench.png"), full_page=True)
        browser.close()
    print("wrote", ", ".join(sorted(f.name for f in OUT.glob("*.png"))))


if __name__ == "__main__":
    main()
