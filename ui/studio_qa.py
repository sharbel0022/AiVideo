"""Synthetic-only Playwright acceptance. No signed-in or API request is submitted.

Run with FILMSTUDIO_HOME pointing at an installed Filmverkstan. Use a disposable
database for each test. The browser's two external capability states are simulated
only for the approval dialog test. Backend remains in offline mode throughout.
"""
from pathlib import Path
import json
import os
import tempfile

from playwright.sync_api import expect, sync_playwright

from browser_qa import HOME, OUT, prepare, serve, shot, result, log


def exercise(page, url, work):
    def btn(label):
        return page.get_by_role("button", name=label, exact=True)

    def state():
        return page.request.get(url + "api/state").json()

    def recent(kind):
        return next(j for j in state()["jobs"] if j["kind"] == kind)

    page.set_default_timeout(20000)
    page.goto(url)
    btn("Öppna i studion").click()
    btn("AI-regi").click()
    page.get_by_label("Din filmidé").fill("En vinterfilm i en sal med en nyckel.")
    page.get_by_label("Driftläge").select_option("offline")
    btn("Testa 2 s").click()
    expect(page.locator(".sheet")).to_be_visible(timeout=90000)
    assert recent("analyze")["result"]["analysis"]["seconds"] == 2
    shot(page, "director")
    log("Två sekunder, lokal analys och kontaktkarta")

    btn("Skapa lokal plan").click()
    expect(btn("Öppna som nytt projekt")).to_be_enabled(timeout=40000)
    direct = recent("direct")
    assert direct["result"]["provider"] == "offline"
    assert direct["result"]["project"]["shots"][0]["sourceAssetId"] == "demoOriginal"
    assert direct["params"]["approved"] is False
    links = page.locator(".plan a")
    assert links.count() == 6
    for link in links.all():
        response = page.request.get(url.rstrip("/") + link.get_attribute("href"))
        assert response.ok and response.json()["provider"] == "offline"
    log("Offlineplan med källa och sex nedladdningsbara JSON-filer")

    # Mock discovery only. No submit, API key, account or browser login.
    page.route("**/api/director", lambda route: route.fulfill(json={
        "model": "gpt-6.3-astra", "offline": False, "chatgpt": True,
        "codex": True, "api": True, "projectUsd": 2, "estimateUsd": 1,
        "maxCalls": 2, "imageGeneration": False
    }))
    btn("Redigera").click()
    btn("AI-regi").click()
    page.get_by_label("Driftläge").select_option("codex")
    btn("Granska överföring").click()
    expect(page.get_by_role("dialog")).to_contain_text("En vinterfilm i en sal med en nyckel.")
    expect(page.get_by_role("dialog")).to_contain_text('"times"')
    expect(btn("Skicka med Codex")).to_be_disabled()
    page.get_by_role("checkbox").check()
    expect(btn("Skicka med Codex")).to_be_enabled()
    shot(page, "transfer")
    page.keyboard.press("Escape")
    expect(btn("Granska överföring")).to_be_focused()
    page.get_by_label("Driftläge").select_option("api")
    expect(btn("Granska överföring")).to_be_disabled()
    page.get_by_label("Kostnadstak").fill("1")
    btn("Granska överföring").click()
    expect(btn("Godkänn och betala")).to_be_disabled()
    page.keyboard.press("Escape")
    assert recent("direct")["id"] == direct["id"]
    page.unroute("**/api/director")
    log("Simulerad tillgång, förhandsgranskning och avbrott före Codex samt API")

    btn("Redigera").click()
    btn("Masker").click()
    expect(page.locator(".maskLayers button")).to_have_count(9)
    btn("Ansikte").click()
    page.get_by_label("IDENTITY LOCK").check()
    canvas = page.locator("canvas.paint")
    canvas.focus()
    page.keyboard.press("Enter")
    page.keyboard.press("Shift+ArrowUp")
    page.keyboard.press("Shift+ArrowLeft")
    page.keyboard.press("Enter")
    btn("Garderob").click()
    page.get_by_label("Välj plagg").select_option(label="Militäruniform")
    page.get_by_label("Referens för aktuell ruta").select_option("demoReference")
    btn("Godkänn för ruta 0").click()
    btn("Miljö").click()
    page.get_by_label("Välj miljö").select_option(label="Militärförläggning")
    page.get_by_role("combobox", name="Bakgrund", exact=True).select_option("demoHall")
    page.get_by_label("Följ kamerarörelse").check()
    btn("Lager").click()
    page.get_by_label("Nytt lager").select_option("demoWinter")
    expect(page.locator(".overlayTrack button")).to_have_count(1)
    expect(page.locator(".layerView video")).to_be_visible()
    page.get_by_role("slider", name="Opacitet").press("ArrowLeft")
    page.wait_for_timeout(1200)
    shot(page, "layers")
    scene = state()["projects"][0]["shots"][0]
    assert scene["edit"]["identityLock"] and any(m["layer"] == "face" for m in scene["masks"])
    assert scene["edit"]["overlays"][0]["opacity"] == .99
    assert scene["edit"]["garmentGuides"] == [{"assetId":"demoReference", "frame":0}]
    assert scene["edit"]["backgroundId"] == "demoHall" and scene["edit"]["followCamera"]
    assert "olive-green" in scene["wardrobe"] and "barracks" in scene["background"]
    log("Tangentbordsritning, strikt skydd, plaggreferens, miljö och videolager")

    btn("Exportera").click()
    page.get_by_label("Exportprofil").select_option("360")
    btn("Exportera prov").click()
    expect(page.locator(".job").first).to_contain_text("Klart", timeout=120000)
    exported = recent("export")["result"]
    metrics = exported["metrics"]
    assert metrics["duration"] == 2 and metrics["lockedSegments"] > 0
    assert metrics["width"] == 640 and metrics["height"] == 360
    assert metrics["maxProtectedDifference"] == 0
    expect(page.locator(".job").first).to_contain_text("Identity Lock")
    result["preview"]=metrics
    expect(page.locator(".meter")).to_contain_text("RAM")
    page.keyboard.press("Escape")
    log("Preview-export med identitetskontroll samt systemmätare")

    btn("Kvalitet").click()
    page.get_by_label("Redigerad video").select_option(exported["assetId"])
    btn("Testa 2 s").click()
    expect(page.locator(".sheet")).to_be_visible(timeout=90000)
    assert recent("inspect")["result"]["analysis"]["seconds"] == 2
    data = page.get_by_role("link", name="Mätvärden per ruta").get_attribute("href")
    measured = page.request.get(url.rstrip("/") + data)
    assert measured.ok and len(measured.text().splitlines()) > 1
    btn("Spela jämförelse").click()
    page.wait_for_function("() => document.querySelector('.screening video')?.readyState >= 1")
    shot(page, "quality")
    with page.expect_download() as downloading:
        page.get_by_role("link", name="Jämförelsefilm").click()
    dest = work / "quality.mp4"
    downloading.value.save_as(dest)
    assert dest.stat().st_size > 10000
    log("Jämförelse av original och export, mätvärden och hämtad MP4")

    for width in (1600, 1050, 768, 390):
        page.set_viewport_size({"width":width,"height":920})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        shot(page, "quality-"+str(width))
    log("Kvalitetsvyn på bred och smal skärm")
    assert not result.get("overlap"), result.get("overlap")


def run():
    os.environ["FILMSTUDIO_OFFLINE"] = "1"
    (HOME / "cache").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="studio-", dir=HOME/"cache") as path:
        root = Path(path).resolve()
        os.environ["FILMSTUDIO_HOME"] = str(root)
        prepare(root)
        with serve(root) as port, sync_playwright() as pw:
            url = f"http://127.0.0.1:{port}/"
            channel = "chrome" if Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe").is_file() else "msedge"
            browser = pw.chromium.launch(channel=channel,headless=True,args=["--disable-background-networking","--disable-sync","--no-first-run"])
            page = browser.new_page(viewport={"width":1280,"height":720})
            def guard(route):
                request = route.request
                if request.url.startswith((url,"blob:","data:")):
                    if request.url == url+"api/jobs" and request.method == "POST":
                        body = request.post_data_json
                        if body["kind"] == "codex_image" or body.get("params",{}).get("approved"):
                            result["external"].append("blocked")
                            return route.abort()
                    return route.continue_()
                result["external"].append("blocked")
                return route.abort()
            page.context.route("**/*",guard)
            page.on("pageerror", lambda e:result["console"].append(str(e)[:150]))
            page.on("response", lambda r:result["requestErrors"].append(r.status) if r.status>=400 else None)
            try:
                exercise(page,url,root)
                assert not any(result[k] for k in ("console","requestErrors","external")),result
                result["status"]="Godkänt"
            except Exception:
                page.screenshot(path=OUT/"studio-error.png")
                raise
            finally:
                browser.close()


if __name__=="__main__":
    try:
        run()
    finally:
        (OUT/"studio.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
