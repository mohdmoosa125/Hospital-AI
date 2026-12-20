"""Run against a local synthetic demo with Playwright and Edge."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    for width, lang in [(1366,"en"), (390,"hi")]:
        page = browser.new_page(viewport={"width":width,"height":850})
        page.set_default_timeout(6000)
        page.on("pageerror", lambda e: print("Browser error", e))
        page.goto(sys.argv[1], wait_until="networkidle")
        page.select_option("#lang-select", lang)
        page.wait_for_timeout(400)
        def tab(name):
            page.locator("#nav-"+name).evaluate("el=>el.click()")
        tab("assistant")
        page.fill("#asst-input", "knee pain in Bhopal" if lang == "en" else "भोपाल घुटने में दर्द")
        page.press("#asst-input","Enter")
        expect(page.locator("#asst-result")).to_contain_text("Bansal Hospital")
        page.locator("#asst-result summary").first.click()
        expect(page.locator("#asst-result details[open]")).to_be_visible()
        tab("estimator")
        for key, total in [("OPD", "500"), ("CBC","750"), ("FOLLOW_UP","950")]:
            page.select_option("#est-select","SYN-BPL-01-" + key)
            page.click("#est-add-btn")
            expect(page.locator("#est-total-value")).to_contain_text(total)
        tab("compare")
        for i in range(1,4):
            page.select_option(f"#cmp-h{i}", f"SYN-BPL-0{i}", timeout=4000)
        page.select_option("#cmp-service","OPD",timeout=4000)
        page.click("#cmp-run-btn")
        expect(page.locator("#cmp-output")).to_contain_text("600")
        tab("plan")
        page.click("#plan-consent-btn")
        page.fill("#plan-label","Demo visit")
        page.fill("#plan-due","2027-01-12")
        page.fill("#plan-planned","500")
        page.click("#plan-form summary")
        page.select_option("#plan-kind","Appointment")
        page.fill("#plan-actual","450")
        page.click("#plan-form button[type=submit]")
        expect(page.locator("#plan-tbody")).to_contain_text("Demo visit")
        tab("bills")
        page.click("#view-bills summary[data-t=report_title]")
        page.set_input_files("#report-file", Path(__file__).resolve().parents[1]/"static/sample-cbc.pdf")
        page.check("#report-form input[type=checkbox]")
        page.click("#report-form .btn-primary")
        expect(page.locator("#report-output")).to_contain_text("250000")
        page.click("#report-form button[type=reset]")
        expect(page.locator("#report-output")).to_be_empty()
        print(width, lang, "passed")
        page.close()
    browser.close()
