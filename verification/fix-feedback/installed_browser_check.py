import json
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path("D:/Harmony/verification/fix-feedback/installed")
out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,executable_path="C:/Users/Admin/AppData/Local/ms-playwright/chromium-1255/chrome-win64/chrome.exe")
    page=browser.new_page(viewport={"width":1440,"height":1200})
    errors=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    page.goto("http://127.0.0.1:8765")
    page.wait_for_load_state("networkidle")
    with page.expect_response(lambda r:r.url.endswith("/api/harmonize") and r.request.method=="POST") as pending:
        page.get_by_role("button",name="Гармонизовать мелодию",exact=True).click()
    result=pending.value.json()
    assert result["is_success"] and result["analysis"]["sections"]
    assert any(s.get("request",{}).get("rule_ids") for s in result["module_trace"])
    page.get_by_role("heading",name="Крупные разделы мелодии",exact=True).wait_for()
    page.get_by_text("Как модули передавали задачу",exact=True).click()
    page.get_by_text("Проблемная нота №",exact=False).first.wait_for()
    page.get_by_role("heading",name="Мелодия → функции → ноты",exact=True).scroll_into_view_if_needed()
    page.screenshot(path=str(out/"ui-feedback.png"))
    with page.expect_download() as download:
        page.get_by_role("button",name="Скачать MusicXML",exact=True).click()
    download.value.save_as(str(out/"ui-export.musicxml"))
    assert (out/"ui-export.musicxml").stat().st_size>100
    assert not errors,errors
    (out/"browser-result.json").write_text(json.dumps({"ok":True,"sections":result["analysis"]["sections"],"trace_steps":len(result["module_trace"]),"page_errors":errors,"musicxml_bytes":(out/"ui-export.musicxml").stat().st_size},ensure_ascii=False,indent=2),encoding="utf-8")
    print("Browser: sections, concrete requests, actual API solve and MusicXML download passed")
    browser.close()
