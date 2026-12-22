from packages import *
from playwright.sync_api import sync_playwright
import hashlib,base64
import sys
def verify(folder):
    proof={}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking','--disable-sync','--no-first-run'])
        page=browser.new_page(viewport={'width':1400,'height':900})
        page.route('http://**/*',lambda route:route.abort())
        page.route('https://**/*',lambda route:route.abort())
        for title,files in [('Nyckeln till slottet',['movie']),('Jämförelse',['comparison','vace-compare'])]:
            path=folder/(title+'.html')
            parts=path.read_text('utf8').split('data:video/mp4;base64,')[1:]
            assert len(parts)==len(files)
            page.goto(path.as_uri(),wait_until='domcontentloaded')
            for index,name in enumerate(files):
                payload=base64.b64decode(parts[index].split('"')[0])
                assert payload==(H/'exports/demo'/(name+'.mp4')).read_bytes()
                v=page.locator('video').nth(index)
                v.evaluate('async v=>{v.muted=true; await v.play()}')
                if name=='movie' and not (H/'reports/playback.png').exists():
                    page.wait_for_function('document.querySelector("video").currentTime>5.85',timeout=20000)
                    page.screenshot(path=str(H/'reports/playback.png'))
                page.wait_for_function('idx=>document.querySelectorAll("video")[idx].ended',arg=index,timeout=30000)
                proof[name]=v.evaluate('v=>({seconds:v.duration,frames:v.getVideoPlaybackQuality().totalVideoFrames,dropped:v.getVideoPlaybackQuality().droppedVideoFrames,ended:v.ended,error:v.error})')
                proof[name]['sha256']=hashlib.sha256(payload).hexdigest()
        browser.close()
    print(proof)
    atomic(H/'reports/playback.json',proof)
if __name__=='__main__':verify(Path(sys.argv[1]))
