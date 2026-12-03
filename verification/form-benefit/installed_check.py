# ruff: noqa: E402
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen
ROOT = Path("D:/Harmony")
sys.path.insert(0, str(ROOT))
from src.harmony.core.metric import MetricGrid
from src.harmony.core.types import Key
import src.harmony.workflow as module
from playwright.sync_api import sync_playwright
out = ROOT / "verification/form-benefit/installed"
out.mkdir(parents=True, exist_ok=True)
cases = {c["id"]: c for c in json.loads((ROOT / "verification/fix-feedback/corpus.json").read_text(encoding="utf-8"))}
results = {}
for name, limit in [("ode_30", 123.35), ("noel_13", 70.4)]:
    c = cases[name]
    key = Key.parse(c["key"])
    grid = MetricGrid(c["meter"], durations=[n["duration"] for n in c["melody"]]).to_list()
    melody = [dict(pitch=n["pitch"], duration=g["duration"]) for n, g in zip(c["melody"], grid)]
    payload = dict(melody=melody, key=dict(tonic=key.tonic, mode=key.mode), time_signature=c["meter"], max_plans=50)
    response = urlopen(Request("http://127.0.0.1:8765/api/harmonize", data=json.dumps(payload).encode(), headers={"Content-Type":"application/json"}), timeout=30)
    data = json.load(response)
    (out / (name + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    assert data["is_success"], data
    assert data["candidates"][0]["cost"] <= limit, data["candidates"][0]["cost"]
    results[name] = data["candidates"][0]["cost"]
assert str(Path(module.__file__).resolve()).lower().startswith(str(ROOT).lower())
c = cases["noel_13"]
grid = MetricGrid(c["meter"], durations=[n["duration"] for n in c["melody"]]).to_list()
names = ["C","C#","D","D#","E","F","F#","G","G#","A","A#","B"]
text = ", ".join(f"{names[n['pitch']%12]}{n['pitch']//12-1}:{g['duration']}" for n,g in zip(c["melody"],grid))
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True, executable_path="C:/Users/Admin/AppData/Local/ms-playwright/chromium-1255/chrome-win64/chrome.exe")
    page=browser.new_page(viewport={"width":1440,"height":1200})
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto("http://127.0.0.1:8765")
    page.wait_for_load_state("networkidle")
    page.get_by_role("group",name="Размер (метр)",exact=True).get_by_role("button",name=c["meter"],exact=True).click()
    page.get_by_placeholder("Ввод строкой:",exact=False).fill(text)
    with page.expect_response(lambda r:r.url.endswith("/api/parse-text")):
        page.get_by_role("button",name="Распознать",exact=True).click()
    page.wait_for_timeout(300)
    key=Key.parse(c["key"])
    page.get_by_label("Тональность (24 тональности)").select_option(f"{key.tonic}:{key.mode}")
    with page.expect_response(lambda r:r.url.endswith("/api/harmonize") and r.request.method=="POST",timeout=30000) as pending:
        page.get_by_role("button",name="Гармонизовать мелодию",exact=True).click()
    data=pending.value.json()
    assert data["is_success"] and data["candidates"][0]["cost"] <=70.4
    assert any(s["reason"]=="form_revision_selected" for s in data["module_trace"])
    page.get_by_text("Как модули передавали задачу",exact=True).click()
    page.get_by_text("Новая разметка улучшила результат — оставляем её",exact=False).first.wait_for()
    page.get_by_text("Новая разметка улучшила результат — оставляем её",exact=False).first.scroll_into_view_if_needed()
    page.screenshot(path=str(out/"noel-revision.png"))
    with page.expect_download() as download:
        page.get_by_role("button",name="Скачать MusicXML",exact=True).click()
    download.value.save_as(str(out/"noel.musicxml"))
    assert not errors,errors
    results["browser_errors"]=errors
    results["browser_cost"]=data["candidates"][0]["cost"]
    results["scripts"]=page.locator("script[src]").evaluate_all("nodes => nodes.map(n => n.src)")
    browser.close()
(out/"summary.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
print(results)
