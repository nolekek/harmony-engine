import sys
from playwright.sync_api import sync_playwright
sys.stdout.reconfigure(encoding="utf-8")
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,executable_path="C:/Users/Admin/AppData/Local/ms-playwright/chromium-1255/chrome-win64/chrome.exe")
    page=browser.new_page(viewport={"width":1440,"height":1200})
    page.goto("http://127.0.0.1:8766")
    page.wait_for_load_state("networkidle")
    print(page.locator("body").inner_text()[:6000])
    print("BUTTONS",page.get_by_role("button").all_text_contents())
    page.screenshot(path="verification/fix-feedback/ui-initial.png",full_page=True)
    browser.close()
