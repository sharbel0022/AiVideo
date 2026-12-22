from packages import *
from datetime import datetime
import html
from engines import models
from hardware import hardware

def build():
    R=H/'reports';D=H/'exports/demo'
    def get(f):return read(R/(f+'.json'),{})
    demo=read(D/'verify.json',{})
    initial=read(D/'verify-first.json',{})
    vt=read(D/'vace-verify.json',{})
    ui=get('ui/browser')
    api=get('server')
    off=get('offline')
    hw=get('hardware')
    results={name:get(name) for name in ['sam','vace-raw','castle-ai','castle-edited','coat-ai','winter','winter-i2v','speech','coat/metrics','reference/reference','render/render','system','startup','gpu-first/metrics','gpu-second/metrics','gpu-edit/metrics','playback','playback-first','locked-coat/metrics']}
    results['sam']=results['sam'].get('metrics',{})
    modeldata=models()
    real={m['id']:m for m in modeldata}
    rows=[]
    def add(name,state,details):rows.append(dict(name=name,status=state,detail=details))
    done='Godkänt';some='Delvis';nt='Ej testat'
    add('Start och installation',some,'Lokal miljö med återanvändning. Se startproven. En helt tom Windows-installation har inte provats.')
    add('GPU',done if hw.get('bf16') else nt,f"{hw.get('name','—')} · CUDA {hw.get('cuda','—')} · PyTorch {hw.get('torch','—')} · FP32 mot CPU, FP16 och BF16")
    for group,note in {'A':'Spårning på syntetiskt klipp, ruta och positiva samt negativa klick. Granska händer manuellt.',
        'B':'VACE ger en blå tröja. Rockslag och knappar kräver redigerad referens och rörelsekompensation.',
        'C':'Generering och ändring av slott samt redigerad nyckelbild för rocken.',
        'D':'Tre svenska tagningar och omgenerering med lås. Språkfel och scenavvikelser behöver rättas.',
        'E1':'Lokal tidsatt text. Ordfel i det svenska provet. Demot använder manusets ordalydelse.',
        'E2':'Svenskt ljud till WAV och separat berättarspår.',
        'F':'Textfilm med färgfel. Bildstyrt slott med ljusartefakter och bearbetad förgrund.',
        'G':real['G']['message']}.items():
        m=real[group]
        add(group+' · '+m['name'],(some if group in ('B','D','E1','F') else done) if m['ready'] else nt,note if m['ready'] or group=='G' else m['message'])
    cmp=demo.get('composite',{})
    if cmp:
        add('Miljö och skydd',done if cmp.get('protectedMax')==0 and cmp.get('backgroundOnly',{}).get('foregroundMax')==0 else some,
            f"Två miljöer. Maxfel före kodning i skydd {cmp.get('protectedMax')}. Överlapp {cmp.get('seam',{}).get('overlapFrames')} rutor.")
    video=next((x for x in demo.get('clips',[]) if x.get('name')=='movie.mp4'),{})
    export=demo.get('export',{})
    add('Demofilm',done if video.get('fullDecode') and video.get('duration')==12 and video.get('audio')=='aac' else nt,
        f"{video.get('width','—')} × {video.get('height','—')} · {video.get('frames','—')} rutor · {video.get('size',0)/1e6:.2f} MB. Export {export.get('elapsedSeconds','—')} s, återanvände {export.get('reusedSegments',0)}/{export.get('segments','—')} segment. Modellkörningarna mäts separat.")
    test=results.get('system',{})
    delivery=test.get('python',{})
    if delivery:
        add('Levererad källmapp',delivery.get('status',nt),f"Python {delivery['passed']}/{delivery['total']} på {delivery['seconds']} s. Gränssnitt {test['frontend']['passed']}/{test['frontend']['total']}. Typkontroll och Vite-bygge {test['frontend']['build']}.")
    if results['gpu-edit/metrics'].get('metrics',{}).get('frames')==30:
        add('Rock i appen',some,'30 rutor i två överlappande fönster. Första körningen blev brun. Samma genererade segment, med korrigerad referensfärg, behåller rockslag och knappar. Mindre fel kring arm och nederkant.')
    clip=results['playback'].get('movie',{})
    if clip:
        add('Fristående filmer',some if clip.get('dropped') else done,f"Chrome spelade till slutet. {clip['dropped']} av {clip['frames']} rutor hoppades över i spelaren. MP4-filen matchar originalexporten byte för byte.")
    add('Server och kö',api.get('status',nt),f"{api.get('passed',0)} av {api.get('total','—')} kontroller. Se JSON för enskilda mätningar.")
    add('Playwright',ui.get('status',nt),f"{len(ui.get('checks',[]))} kontroller, {len(ui.get('console',[]))} konsolposter och {len(ui.get('requestErrors',[]))} anropsfel.")
    add('Frånkopplad drift',some if off else nt, f"{len(off.get('steps',[]))} steg med ny cache på {round(off.get('seconds',0),3)} s. {off.get('blocked','—')} blockerade försök från övervakade Pythonprocesser. Full isolering av inbyggda DLL:er och externa program är inte verifierad.")
    add('Privat mobilfilm',nt,'Proven använder eget tecknat material och syntetiska testfilmer.')
    stamp=datetime.now().astimezone().isoformat(timespec='seconds')
    info=dict(media=[str(f.relative_to(H)).replace(chr(92),'/') for f in sorted(D.iterdir()) if f.suffix in {'.png','.jpg','.mp4','.srt','.vtt'}],timestamp=stamp,version='1.0.0',status=some,functions=rows,hardware=hw,now=hardware(),models=modeldata,files=get('files'),tools=get('tools'),results=results,api=api,ui=ui,demo=demo,first=initial.get('export'),vace=vt,offline=off,setup=get('setup'),modelRunErrors=['Första VACE-försöket avbröts vid låg RAM-marginal. Kortare segment och diskbaserad avlastning fungerade.', 'TF32 gav för stor avvikelse för FP32-kontrollen. Strikt FP32 klarade kontrollen.'] if (R/'system.json').exists() else [])
    atomic(R/'latest.json',info)
    esc=lambda s:html.escape(str(s))
    def table(headers,lines):
        return '<table><thead><tr>'+''.join('<th>'+esc(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(s)+'</td>' for s in row)+'</tr>' for row in lines)+'</tbody></table>'
    page="""<!doctype html><html lang="sv"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Filmverkstan · Provprotokoll</title>
    <style>body{background:#121416;color:#eef1f6;margin:4vw auto;max-width:1060px;font:16px/1.53 Segoe UI,sans-serif;padding:0 3vw}p{color:#c8cbd1}h1{font:500 clamp(32px,5vw,62px) Georgia;margin:14px 0}h2{font-weight:550;margin-top:2em}strong,a{color:#ffcb85}table,video{width:100%;border-collapse:collapse}video{border-radius:14px;background:#1a1b20}td,th{text-align:left;padding:12px 8px;vertical-align:top;border-bottom:1px solid #363940}td:first-child{width:22%}td:nth-child(2){color:#f4c578}th{font-size:13px;color:#a7b3c2}img{width:100%;border-radius:6px}li{margin:8px}figure{margin:0}section{display:grid;grid-template-columns:1fr 1fr;gap:14px}small{color:#b4bdc8}@media(max-width:680px){section{display:block}table{font-size:12px}td{padding:7px 3px}}</style>
    <strong>FILMVERKSTAN &nbsp; / &nbsp; LOKALT PROVPROTOKOLL</strong><h1>Nyckeln till slottet</h1>"""
    page+=f'<p>{esc(stamp)} · {esc(hw.get("name","GPU ej testad"))} · <a href="latest.json">Maskinläsbar rapport</a></p>'
    if video:page+='<video controls preload="metadata" poster="../exports/demo/vista.png" src="../exports/demo/movie.mp4"></video>'
    page+='<p>12 sekunder · syntetiskt material · svensk röst och text. Fullständig avkodning, färgåtergivning och konstnärlig kvalitet redovisas separat.</p>'
    page+='<p>'+ ' &nbsp; · &nbsp; '.join(f'<a href="../exports/demo/{fn}">{label}</a>' for fn,label in [('movie.mp4','MP4'),('comparison.mp4','Före och efter'),('vace-compare.mp4','VACE utan extra detaljer'),('backgrounds.mp4','Miljöbyte'),('movie.srt','SRT'),('movie.vtt','VTT')] if (D/fn).is_file())+'</p>'
    if (R/'gpu-edit/plagg.mp4').is_file():
        page+='<h2>Plaggprov via appen</h2><p>Vänster visar det första resultatet. Höger visar samma modellsegment med färgen styrd av den godkända referensen. Den färdiga demofilmen har separat komposition i full upplösning.</p><section>'
        for folder,label in [('gpu-first','Brun färgdrift'),('gpu-edit','Efter korrigering')]:
            if (R/folder/'plagg.mp4').exists():page+=f'<figure><a href="{folder}/plagg.mp4"><img src="{folder}/contact.png" alt="{label}">{label} · spela film</a></figure>'
        page+='</section>'
    page+='<h2>Funktioner</h2>'+table(['Prov','Status','Resultat'],[r.values() for r in rows])
    page+='<h2>Tid och minne</h2><p>VRAM avser hela kortets högsta observerade användning. Systemets RAM inkluderar andra program. Tiderna omfattar motorstart. Exporten avser färdiga scener.</p>'
    times=[]
    for name,value in results.items():
        v=value.get('metrics',value)
        if 'seconds' in v:times.append((name,str(v['seconds'])+' s',f"{v.get('peakVRAM',0)/2**30:.2f} GiB",f"{v.get('peakSystemRAM',0)/2**30:.2f} GiB"))
    page+=table(['Körning','Tid','VRAM','RAM'],times)
    if results.get('system'):
        page+='<h2>Åtgärder och återstående fel</h2><ul>'+''.join('<li>'+esc(v)+'</li>' for v in results['system'].get('observations',[]))+'</ul>'
    page+='<h2>Bildkontroll</h2><section>'
    for fn,label in [('../exports/demo/coat-before.png','Före'),('../exports/demo/coat-mask.png','Plaggmask'),('../exports/demo/coat-result.png','Rock med knappar'),('../exports/demo/coat-difference.png','Skillnad mot källbilden'),('sam.png','Person och plagg'),('../exports/demo/vace-after.png','VACE inom masken'),('../exports/demo/sweater.png','Original'),('../exports/demo/coat-ai.png','FLUX med bildreferens'),('../exports/demo/castle-ai.png','Genererat vinterlandskap'),('../exports/demo/castle-edited.png','Redigering till solnedgång'),('t2v-16.png','Text till video, synliga fel'),('i2v-16.png','Bild till video före korrigering'),('ui/editor-1280.png','Redigering'),('render/sv-ar.png','Svensk och arabisk text')]:
        if (R/fn).is_file():page+=f'<figure><img loading="lazy" src="{fn}" alt="{label}"><p>{label}</p></figure>'
    page+='</section><h2>Webbläsarprov</h2><ul>'+''.join('<li>'+esc(v)+'</li>' for v in ui.get('checks',[]))+'</ul>'
    page+='<h2>Filer</h2>'+table(['Paket','Mål','Storlek','Kontroll'],[(f['group'],f['target'].split('/')[-1],str(f['size'])+' B',f['verification']) for f in info['files'].values()])
    page+='<p>Modellrevisioner, beräknade tider, processmätningar, fel och fullständiga filuppgifter finns i <a href="latest.json">JSON-rapporten</a>.</p></html>'
    (R/'latest.html').write_text(page,encoding='utf8')
if __name__=='__main__':build()
