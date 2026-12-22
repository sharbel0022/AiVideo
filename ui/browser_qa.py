"""Exercise the real local UI in a fresh test home and a private headless browser profile."""
from pathlib import Path
import contextlib, os, shutil, socket, sys, tempfile, threading, time, json, traceback, subprocess
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright, expect
import uvicorn

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
HOME=Path(os.environ.get("FILMSTUDIO_HOME") or BASE).resolve()
OUT=HOME/"reports/ui"
OUT.mkdir(exist_ok=True,parents=True)
os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",DO_NOT_TRACK="1")
result={"started":datetime.now(timezone.utc).isoformat(),"status":"Misslyckat","checks":[],"requestErrors":[],"console":[],"external":[],"screens":[]}
def log(what):
    result["checks"].append(what)
    print(what,flush=True)
def write():
    (OUT/"browser.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
def prepare(test):
    (test/"tools").mkdir()
    for tool in ("ffmpeg.exe","ffprobe.exe"):
        try: os.link(HOME/"tools"/tool,test/"tools"/tool)
        except OSError: shutil.copyfile(HOME/"tools"/tool,test/"tools"/tool)
    # Only reuse previously checked offline speech assets and their published verification data.
    (test/"reports").mkdir()
    for name in ("files.json","speech.json"):
        if (HOME/"reports"/name).exists():shutil.copyfile(HOME/"reports"/name,test/"reports"/name)
    for entry in json.loads((BASE/"models.lock.json").read_text(encoding="utf-8-sig")):
        if entry["group"] not in ("E1","E2"):continue
        origin=HOME/"models"/entry["target"]
        dest=test/"models"/entry["target"]
        if not origin.is_file():continue
        assert origin.resolve().is_relative_to(HOME/"models") and dest.resolve().is_relative_to(test/"models")
        dest.parent.mkdir(parents=True,exist_ok=True)
        try:os.link(origin,dest)
        except OSError:shutil.copy2(origin,dest)
    demo=HOME/"exports/demo"
    copy=test/"exports/demo"
    copy.mkdir(parents=True)
    data=json.loads((demo/"project.json").read_text(encoding="utf-8-sig"))
    for name in ["project.json"]+[a["file"] for a in data["_assets"]]:
        if (demo/name).resolve().parent!=demo or Path(name).name!=name: raise ValueError("Invalid demo path")
        shutil.copyfile(demo/name,copy/name)
@contextlib.contextmanager
def serve(test,port=0):
    from server import create_app
    app=create_app(test)
    sock=socket.socket()
    sock.bind(("127.0.0.1",port))
    port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning",access_log=False))
    thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
    thread.start()
    try:
        until=time.monotonic()+70
        while not server.started:
            if time.monotonic()>until or not thread.is_alive(): raise TimeoutError("Server startup failed")
            time.sleep(.1)
        yield port
    finally:
        server.should_exit=True
        thread.join(timeout=20)
        sock.close()
        if thread.is_alive():raise TimeoutError("Test server failed to stop")
def shot(page,name):
    page.wait_for_timeout(350)
    page.screenshot(path=OUT/(name+".png"),animations="disabled")
    result["screens"].append(name+".png")
    overlap=page.evaluate("""() => {
      const bad=[];let rects=[];
      for(let el of document.querySelectorAll('header > :not(.grow), .choices>button,.bench>*,.timeline,.transport>*,.homeTitle>*,.previewButtons button')){
        let r=el.getBoundingClientRect(); if(!r.width || !r.height)continue;
        if(r.left<-.5 || r.right>innerWidth+.5)bad.push(el.className+' horizontal overflow');
        if(r.bottom>innerHeight+1&&el.closest('.editor'))bad.push(el.className+' vertical overflow');
        for(let [n,b] of rects) if(el.parentElement===n.parentElement && Math.min(b.right,r.right)-Math.max(b.left,r.left)>1 && Math.min(b.bottom,r.bottom)-Math.max(b.top,r.top)>1)bad.push(n.className+' overlaps '+el.className)
        rects.push([el,r])
      }
      return bad
    }""")
    if overlap:result.setdefault("overlap",{})[name]=overlap
def run(test,pw):
    browser=pw.chromium.launch(channel="chrome" if Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe").is_file() else "msedge",headless=True,args=["--disable-background-networking","--disable-sync","--no-first-run"])
    ctx=browser.new_context(viewport={"width":1280,"height":720},accept_downloads=True)
    page=ctx.new_page()
    page.on("console",lambda msg:result["console"].append(msg.text[:240]) if msg.type in ("error","warning") else None)
    page.on("pageerror",lambda e:result["console"].append(str(e)[:240]))
    page.on("response",lambda r:result["requestErrors"].append([r.status,r.url.split("?")[0]]) if r.status>=400 else None)
    def guard(route):
        if route.request.url.startswith(("http://127.0.0.1:"+str(port)+"/","blob:","data:")):route.continue_()
        else:
            result["external"].append(route.request.url.split("/")[2])
            route.abort()
    ctx.route(lambda u:not u.startswith(("http://127.0.0.1:","blob:","data:")),guard)
    page.set_default_timeout(12000)
    def btn(name):return page.get_by_role("button",name=name,exact=True)
    def close():page.keyboard.press("Escape")
    try:
        with serve(test) as port:
            url=f"http://127.0.0.1:{port}/"
            page.goto(url)
            btn("Öppna i studion").wait_for(timeout=30000)
            page.wait_for_function("() => document.querySelector('.hero img')?.naturalWidth > 0")
            shot(page,"start-1280")
            btn("Modeller").click()
            expect(btn("Installation spärrad")).to_be_disabled()
            expect(page.locator("dialog")).to_contain_text("Wan 2.2 Animate")
            close()
            log("Modell G är spärrad med synlig förklaring")
            page.get_by_role("button",name="Spela film").click()
            page.wait_for_function("() => document.querySelector('.mediaView')?.currentTime > .1")
            close()
            log("Demofilm startar i webbläsaren")
            btn("Öppna i studion").click()
            page.wait_for_function("() => document.querySelector('.source video')?.readyState >= 2")
            shot(page,"editor-1280")
            btn("Manus").click()
            shot(page,"story-1280")
            page.locator(".cardButtons").first.get_by_title("Lås scen",exact=True).click()
            page.locator(".cardButtons").first.get_by_title("Flytta scen senare").click()
            expect(page.locator(".cardButtons").nth(1).get_by_title("Lås upp scen",exact=True)).to_be_visible()
            log("Scenlås och omflyttning")
            btn("Redigera").click()
            btn("Ångra (Ctrl+Z)").click()
            btn("Ångra (Ctrl+Z)").click()
            page.locator(".toast").wait_for(state="hidden")
            page.set_viewport_size({"width":1920,"height":1080})
            shot(page,"editor-1920")
            btn("Masker").click()
            shot(page,"mask-1920")
            btn("Skapa").click()
            page.get_by_label("Metod").select_option("vace")
            expect(page.locator(".inspector")).to_contain_text("samma utsnitt och pose")
            page.get_by_label("Godkänd referensbild").select_option("demoReference")
            btn("Generera utan referens").click()
            expect(page.get_by_label("Godkänd referensbild")).to_have_value("")
            log("Plaggbyte har valbar referens med instruktion och ett uttryckligt val utan referens")
            btn("Masker").click()
            page.set_viewport_size({"width":3840,"height":2160})
            shot(page,"editor-3840")
            btn("Till startsidan").click()
            page.set_viewport_size({"width":1280,"height":720})
            with page.expect_file_chooser() as choose:page.get_by_role("button",name="Redigera min video").click()
            choose.value.set_files(test/"exports/demo/original.mp4")
            btn("Masker").wait_for(timeout=50000)
            log("MP4-import via filväljare")
            btn("Masker").click()
            btn("Plagg").click()
            bounds=page.locator("canvas.paint").bounding_box()
            assert bounds
            def draw(start,end):
                def move(pt): page.mouse.move(bounds["x"]+pt[0]*bounds["width"],bounds["y"]+pt[1]*bounds["height"],steps=8)
                move(start)
                page.mouse.down()
                move(end)
                page.mouse.up()
            draw((.35,.67),(.55,.95))
            btn("Pensel").click()
            draw((.32,.72),(.39,.91))
            btn("Sudda").click()
            draw((.32,.72),(.36,.78))
            btn("Ångra (Ctrl+Z)").click()
            btn("Gör om (Ctrl+Y)").click()
            page.wait_for_timeout(1450)
            state=lambda:page.request.get(url+"api/state").json()
            doc=next(d for d in state()["projects"] if d["title"].startswith("original"))
            assert [m["type"] for m in doc["shots"][0]["masks"]]==["box","brush","erase"]
            log("Ruta, korrigeringspensel, sudda, ångra, gör om och autosparande")
            page.get_by_label("Slutruta",exact=False).fill("6")
            btn("Följ rörelse utan AI").click()
            btn("Använd spårning · ruta 0–6").wait_for(timeout=50000)
            btn("Använd spårning · ruta 0–6").click()
            log("Optisk spårning på riktig lokal arbetare och applicering")
            btn("Aktivera").click()
            btn("1 bild").click()
            first=page.locator(".job").first
            expect(first).to_contain_text("Klart",timeout=60000)
            first.get_by_role("button",name="Jämför",exact=True).click()
            shot(page,"before-after")
            btn("Avsluta jämförelse").click()
            log("Bildrendering av färgat plagg och jämförelsereglage")
            btn("Exportera").click()
            btn("Exportera MP4").click()
            first.get_by_role("button",name="Avbryt",exact=True).click()
            expect(first).to_contain_text("Avbrutet",timeout=30000)
            log("Avbrott i export")
            close()
            btn("Till startsidan").click()
            page.goto("about:blank")
        with serve(test,port):
            page.goto(url)
            page.locator(".project").filter(has_text="original").first.click()
            btn("Masker").click()
            expect(btn("Rensa lager")).to_be_disabled()
            btn("Plagg").click()
            expect(btn("Rensa lager")).to_be_enabled()
            btn("Jobbkö").click()
            first=page.locator(".job").first
            first.get_by_role("button",name="Återuppta").click()
            expect(first).to_contain_text("Klart",timeout=120000)
            shot(page,"export")
            with page.expect_download() as downloading:first.get_by_role("link",name="Hämta fil").click()
            dest=test/"download.mp4"
            downloading.value.save_as(dest)
            assert dest.stat().st_size>10000
            done=subprocess.run([test/"tools/ffmpeg.exe","-v","error","-xerror","-i",dest,"-f","null","-"],capture_output=True,timeout=50)
            assert done.returncode==0,done.stderr
            result["bytes"]=dest.stat().st_size
            result["metrics"]=state()["jobs"][0]["result"]["metrics"]
            log("Omstart, bevarade masker, återupptagen export, hämtning och full MP4-avkodning")
            close()
            btn("Ljud").click()
            page.get_by_label("Berättarröst på svenska").fill("Det var en gång en vinter. En blå nyckel låg i snön.")
            btn("Skapa berättarröst").click()
            expect(first).to_contain_text("Lägg på berättarspår",timeout=60000)
            speech_job=state()["jobs"][0]
            assert speech_job["kind"]=="tts" and speech_job["status"]=="done"
            result["tts"]=speech_job["result"]["metrics"]
            first.get_by_role("button",name="Lägg på berättarspår").click()
            log("Lokal talsyntes i Playwright med Piper och nytt berättarspår")
            btn("Text").click()
            page.get_by_label("Tal till text").select_option(speech_job["result"]["assetId"])
            btn("Transkribera").click()
            expect(first).to_contain_text("undertexter",timeout=60000)
            transcript=state()["jobs"][0]
            result["asr"]=transcript["result"]["text"]
            first.get_by_role("button",name="Lägg till").click()
            page.locator(".inspector textarea").fill("Vinter i Sverige · الشتاء في السويد")
            page.locator(".inspector input[type=number]").first.fill("0")
            for ext in ("SRT","VTT"):
                with page.expect_download() as downloading:btn(ext).click()
                dest=test/("caption."+ext.lower())
                downloading.value.save_as(dest)
                assert "الشتاء" in dest.read_text(encoding="utf-8")
            shot(page,"subtitles")
            log("Whisper, korrigering, SRT och VTT med arabisk text")
            with page.expect_download() as downloading:
                btn("Manus").click()
                btn("Spara JSON").click()
            dest=test/"copy.json"
            downloading.value.save_as(dest)
            saved=json.loads(dest.read_text(encoding="utf-8-sig"))
            assert saved["shots"][0]["masks"]
            orig=saved["projectId"]
            saved["shots"][0]["sourceAssetId"]="lost"
            dest.write_text(json.dumps(saved),encoding="utf-8")
            with page.expect_file_chooser() as choose:btn("Läs JSON").click()
            choose.value.set_files(dest)
            btn("Saknas (1)").click()
            original=next(d for d in state()["projects"] if d["projectId"]==orig)
            asset=original["shots"][0]["sourceAssetId"]
            assert asset!="lost"
            page.get_by_label("Saknat ID · lost").select_option(asset)
            btn("Spara ändringar").click()
            page.wait_for_timeout(1400)
            restored=state()["projects"][0]
            assert restored["projectId"]!=orig and restored["shots"][0]["sourceAssetId"]==asset
            log("JSON till nytt projekt, saknad media återlänkad utan ändring av originalet")
            assert not (result["console"] or result["requestErrors"] or result["external"] or result.get("overlap")),result
            log("Konsol, lokala anrop och överlapp vid 1280 × 720, 1920 × 1080 och 3840 × 2160")
            result["status"]="Godkänt"
    except Exception:
        if not page.is_closed():
            page.screenshot(path=HOME/"cache/ui-last-error.png")
            print(page.locator("body").inner_text()[:1000])
        raise
    finally:
        ctx.close()
        browser.close()
if __name__=="__main__":
    try:
        (HOME/"cache").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="ui åäö ",dir=HOME/"cache") as path:
            test=Path(path).resolve()
            os.environ["FILMSTUDIO_HOME"]=str(test)
            prepare(test)
            with sync_playwright() as pw:run(test,pw)
    except Exception as exc:
        result["failure"]=str(exc)[:700]
        raise
    finally:
        result["ended"]=datetime.now(timezone.utc).isoformat()
        write()
