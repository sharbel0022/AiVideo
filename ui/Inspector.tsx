import {useEffect,useState} from 'react'
import {captionsFile,lockMissing,shotEdit,referencesInEdit,ordered,type Overlay,clamp,clock,colors,layers,promptFor,recipes,round,saveFile,sourceTime,uid,type Asset,type Caption,type Mask,type Sound,type Tab,type Edit} from './domain'
import {useStudio} from './store'
import {B,Check,Field,I,ModelButton,Num,Range,Select,Thumb,type Icon} from './widgets'
const layerNames=Object.keys(layers) as Mask['layer'][]
const tools:[Mask['type'],Icon,string][]=[['positive','plus','Positivt klick'],['negative','minus','Negativt klick'],['box','box','Dra en ruta'],['brush','brush','Pensel'],['erase','erase','Sudda']]
const modes:Tab[]=['Klipp','Masker','Skapa','Garderob','Miljö','Lager','Effekter','Ljud','Text']
export const names=(choices:Asset[],empty='Ingen')=>Object.fromEntries([['',empty],...choices.map(a=>[a.id,a.name])])
export function Inspector(){
  const {tab,inspect,s,changeShot,preview,src,p,index}=useStudio()
  const main=tab!=='Text'&&tab!=='Ljud'
  return <section className="inspector" aria-label="Inställningar">
    <div className="tabs wrap">{modes.map(m=><B key={m} aria-pressed={tab===m} onClick={()=>inspect(m)}>{m}</B>)}</div>
    <div className="scroll stack inspectorBody" key={tab+'-'+index}>
      {main&&s?.locked&&<B i="unlock" onClick={()=>changeShot({locked:false})}>Lås upp scenen</B>}
      {main&&!s?<p>Välj ett klipp eller lägg till en scen först.</p>:<fieldset disabled={main&&s?.locked} className="stack">
        {tab==='Klipp'?<Clip/>:tab==='Masker'?<Masks/>:tab==='Skapa'?<Create/>:tab==='Garderob'?<Wardrobe/>:tab==='Miljö'?<Environment/>:tab==='Lager'?<VisualLayers/>:tab==='Effekter'?<Effects/>:tab==='Ljud'?<SoundPanel/>:<TextPanel/>}
      </fieldset>}
    </div>
    {main&&!!src&&<div className="row previewButtons"><B tip="Testa en bild vid spelhuvudet" i="image" onClick={()=>preview(1/p.fps)}>1 bild</B><B i="clock" tip="Testa två sekunder" onClick={()=>preview(2)}>2 s</B><B i="play" className="primary" tip="Rendera hela scenen" onClick={()=>preview()}>Hela</B></div>}
  </section>
}
function Clip(){
  const {s,src,e,p,changeShot,edit,assets,split,frame,inspect}=useStudio()
  if(!s)return null
  return <>
    <h3>Scenens innehåll</h3>
    <Field label="Handling" value={s.action} onChange={action=>changeShot({action})} rows={2}/>
    <Select label="Källmaterial" value={s.sourceAssetId||''} options={names(assets.filter(a=>a.kind!=='audio'),'Ingen fil')} onChange={v=>{
      const a=assets.find(x=>x.id===v)
      changeShot({sourceAssetId:v||null,sourceType:!a?'text':a.kind==='image'?'image':'video',sourceIn:0,masks:[],edit:{}})
    }}/>
    <small>Vid filbyte nollställs masker och effekter. Du kan ångra.</small>
    {src?.warnings?.map(w=><p key={w} className="warning">{w}</p>)}
    <div className="pair"><Num label="Inpunkt (s)" value={s.sourceIn} onChange={sourceIn=>changeShot({sourceIn})}/><Num label="Längd (s)" min={.01} value={s.duration} onChange={duration=>changeShot({duration})}/></div>
    {src?.kind==='video'&&sourceTime(s,s.duration)>src.duration+.01&&<small className="warning">Scenen är längre än källfilen. Kontrollera slutet.</small>}
    <div className="pair"><B onClick={()=>split('in')} disabled={!frame}>Sätt inpunkt</B><B onClick={()=>split('out')} disabled={!frame}>Sätt utpunkt</B></div>
    <div className="pair"><Num label="Toning (s)" value={e.fade??0} max={s.duration/2} onChange={fade=>edit({fade})}/><Num label="Övertoning (s)" value={e.transition??0} max={s.duration/2} onChange={transition=>edit({transition})}/></div>
    <h3>Hastighetskurva</h3>
    <div className="pair"><Num label="Start (×)" min={.1} max={8} value={e.speed??1} onChange={speed=>edit({speed})}/><Num label="Slut (×)" min={.1} max={8} value={e.endSpeed??e.speed??1} onChange={endSpeed=>edit({endSpeed})}/></div>
    <B i="brush" onClick={()=>inspect('Masker')}>Byt miljö eller plagg</B>
  </>
}
function Masks(){
  const {s,e,p,frame,src,tool,setTool,assets,changeShot,edit,model,queueJob,inspect,seek,offset,jobs}=useStudio()
  const max=Math.max(0,Math.ceil((s?.duration||1)*p.fps)-1)
  const [to,setTo]=useState(max)
  if(!s)return null
  if(!src)return <p>Välj ett källklipp under Klipp för att markera områden.</p>
  const marks=s.masks||[],masked=marks.some(m=>m.layer===tool.layer)
  const track=(kind:string,target:number)=>queueJob(kind,{shot:s,fps:p.fps,from:frame,to:target})
  const risk=jobs.find(j=>['track','sam'].includes(j.kind)&&j.params?.shot?.id===s.id&&j.status==='done')?.result?.riskFrames||[]
  return <>
    <div className="lockGroup">
      <Check label="IDENTITY LOCK · strikt" value={e.identityLock} onChange={identityLock=>edit({identityLock})}/>
      {e.identityLock&&<small className={lockMissing(s)?'warning':''}>{lockMissing(s)?'Rita skydd över ansikte, hår, händer, hud eller förgrund.':'Markerade skydd återställs sist, även över text och toning. Granska täckningen på varje ruta.'}</small>}
    </div>
    <div className="row maskLayers">{layerNames.map(key=><B key={key} style={{color:colors[key]}} aria-pressed={tool.layer===key} onClick={()=>setTool({...tool,layer:key,show:true})}>{layers[key]}</B>)}</div>
    <div className="row toolset">{tools.map(([type,i,name])=><B key={type} i={i} tip={name} aria-pressed={tool.type===type} onClick={()=>setTool({...tool,type,show:true})}/>)}</div>
    <small>{tools.find(a=>a[0]===tool.type)?.[2]} · {tool.layer==='person'?'Markera hela personen för att byta miljö.':tool.layer==='garment'?'Täck plagget, även runt kanterna.':tool.layer==='background'?'Begränsa miljöbytet till detta område.':'Markeringar på det här lagret skyddar originalets pixlar.'}</small>
    {tool.type!=='box'&&<Range label="Penselradie (%)" value={tool.size} min={.1} max={15} step={.1} onChange={size=>setTool({...tool,size})}/>}
    <Check value={tool.show} onChange={show=>setTool({...tool,show})} label="Visa masker"/>
    <div className="pair"><B disabled={!marks.some(m=>m.layer===tool.layer&&m.frame===frame)} onClick={()=>changeShot({masks:marks.filter(m=>m.layer!==tool.layer||m.frame!==frame)})}>Rensa ruta</B><B disabled={!masked} onClick={()=>changeShot({masks:marks.filter(m=>m.layer!==tool.layer)})}>Rensa lager</B></div>
    <h3>Spåra från ruta {frame}</h3>
    <div className="row alignBottom"><Num label={'Slutruta (0–'+max+')'} value={Math.min(to,max)} step={1} max={max} onChange={setTo}/><B tip="Till första rutan" i="prev" onClick={()=>setTo(0)}/><B tip="Till sista rutan" i="next" onClick={()=>setTo(max)}/></div>
    <ModelButton model={model('A')} why={!marks.length?'Markera personen eller plagget i bilden först.':''} className="primary" onClick={()=>track('sam',Math.min(to,max))}>Segmentera med AI</ModelButton>
    <B disabled={!marks.length||to===frame} onClick={()=>track('track',Math.min(to,max))}>Följ rörelse utan AI</B>
    <small>Rita egna korrigeringar på andra rutor för att interpolera maskerna. Godkänn ny spårning i jobbkön.</small>
    {risk.length>0&&<div className="warning">Granska osäkra rutor<div className="row wrap">{risk.slice(0,12).map(f=><B key={f} onClick={()=>seek(offset+f/p.fps)}>{f}</B>)}</div></div>}
    <B i="layers" onClick={()=>inspect('Miljö')}>Välj miljö och kanter</B>
    <B i="brush" onClick={()=>inspect('Garderob')}>Öppna garderoben</B>
    <EnvironmentTools/>
    <WardrobeTools/>
  </>
}
function EnvironmentTools(){
  const {s,assets,e,edit}=useStudio()
  const visual=assets.filter(a=>a.kind!=='audio'&&a.id!==s?.sourceAssetId)
  return <>
    <h3>Miljö</h3>
    <Select label="Bakgrund" options={names(visual,'Behåll originalet')} value={e.backgroundId||''} onChange={backgroundId=>edit({backgroundId})}/>
    <Select label="Kort bakgrundsfilm" value={e.loop||'loop'} options={{loop:'Upprepa',freeze:'Frys sista rutan',reverse:'Fram och tillbaka'}} onChange={loop=>edit({loop})}/>
    <Check label="Följ kamerarörelse" value={e.followCamera} onChange={followCamera=>edit({followCamera})}/>
    <Check label="Kontaktskugga" value={e.shadow} onChange={shadow=>edit({shadow})}/>
    <Check label="Färgmatcha miljön" value={e.match} onChange={match=>edit({match})}/>
    <Range label="Bakgrundsoskärpa" value={e.blur??0} max={80} step={1} onChange={blur=>edit({blur})}/>
    <Range label="Reducera färgspill" value={e.spill??0} onChange={spill=>edit({spill})}/>
    <Range label="Kantmjukhet (px)" value={e.feather??2} max={30} step={1} onChange={feather=>edit({feather})}/>
  </>
}
function WardrobeTools(){
  const {s,assets,e,edit,inspect}=useStudio()
  const visual=assets.filter(a=>a.kind!=='audio'&&a.id!==s?.sourceAssetId)
  return <>
    <h3>Plagg</h3>
    <Range label="Marginal (px)" min={-60} max={100} step={1} value={e.margin??0} onChange={margin=>edit({margin})}/>
    <div className="row"><label className="row grow">Snabbfärg<input type="color" value={e.color||'#1b488a'} onChange={v=>edit({color:v.target.value,garmentId:''})}/></label>
    <B onClick={()=>edit({color:e.color?'':'#1b488a',garmentId:''})}>{e.color?'Stäng av':'Aktivera'}</B></div>
    <Select label="Genererat plagg" options={names(visual)} value={e.garmentId||''} onChange={garmentId=>edit({garmentId,color:''})}/>
    <B i="ai" onClick={()=>inspect('Skapa')}>Generera nytt plagg</B>
    <small>Skyddade pixlar återställs sist i kompositionen. Kontrollera rörliga händer och hår i provfilmen.</small>
  </>
}
export function Create(){
  const {s,p,model,changeShot,byId,src,assets,queueJob,show,inspect,pick}=useStudio()
  const [kind,setKind]=useState('image')
  const [seconds,setSeconds]=useState('2')
  const firstRef=s?.referenceIds?.find(id=>!referencesInEdit(s?.edit).includes(id)&&byId(id)?.kind==='image')||(src?.kind==='image'?src.id:'')
  const [reference,setReference]=useState(firstRef)
  useEffect(()=>setReference(firstRef),[s?.id,firstRef])
  if(!s)return null
  const prompt=promptFor(p,s,recipes[p.style])
  const video=kind==='vace',image=kind==='image'
  const ref=byId(reference)
  const reason=video&&(!src||src.kind!=='video'||!s.masks?.some(m=>m.layer==='garment'))?'Välj källfilm och markera plagget under Masker.':kind==='i2v'&&!ref?'Välj en referensbild.':!s.prompt.trim()&&!s.action.trim()&&!s.wardrobe.trim()&&!s.background.trim()?'Beskriv det du vill skapa.':''
  function run(){
    if(!s)return
    const base={prompt,seed:s.seed}
    queueJob(kind,video?{...base,shot:s,fps:p.fps,referenceId:ref?.id,seconds:seconds==='all'?undefined:Math.min(s.duration,+seconds)}:{...base,assetId:kind==='t2v'?undefined:ref?.id})
  }
  return <>
    <Select label="Metod" options={{image:'Bild från text eller referens',vace:'Generativt plaggbyte',t2v:'Text till video',i2v:'Bild till video'}} value={kind} onChange={setKind}/>
    <Field label="Beskriv resultatet" value={s.prompt} rows={4} hint={s.action||'En vintersal med ljus genom höga fönster…'} onChange={prompt=>changeShot({prompt})}/>
    {video&&<Field label="Plaggets snitt och material" value={s.wardrobe} onChange={wardrobe=>changeShot({wardrobe})}/>}
    <div className="row alignBottom"><Num label="Seed" max={Number.MAX_SAFE_INTEGER} value={s.seed} step={1} onChange={seed=>changeShot({seed})}/><B i="dice" tip="Slumpa seed" onClick={()=>changeShot({seed:Math.floor(Math.random()*1e8)})}/></div>
    {kind!=='t2v'&&<>
      <B i="upload" onClick={()=>pick()}>Importera egen referens</B>
      <Select label="Godkänd referensbild" options={names(assets.filter(a=>a.kind==='image'),'Ingen referens')} value={reference} onChange={v=>{
        setReference(v)
        if(v)changeShot({referenceIds:[v,...s.referenceIds.filter(k=>k!==v)]})
      }}/>
      {ref&&<button className="reference" onClick={()=>show(ref)}><Thumb a={ref}/><span>Granska referens</span></button>}
      {ref&&kind!=='i2v'&&<B i="close" onClick={()=>setReference('')}>Generera utan referens</B>}
      <small>{video?'Välj en redigerad version av klippets första bildruta med samma utsnitt och pose. Referensens detaljer följer plagget med optiskt flöde.':'Spara en ruta med kameraknappen i spelaren. Granska den och välj den som referens innan du genererar.'}</small>
    </>}
    {video&&<><Select label="Omfattning" value={seconds} onChange={setSeconds} options={{'2':'Första två sekunderna',all:'Hela scenen'}}/><B i="brush" onClick={()=>inspect('Masker')}>Justera plaggmask</B></>}
    <details><summary>Fullständig instruktion</summary><p dir="auto">{prompt}</p></details>
    <ModelButton model={model(video?'B':image?'C':'F')} why={reason} className="primary" onClick={run}>{video?'Generera plagg':image?'Generera bild':'Generera video'}</ModelButton>
    <small>Varje variant sparas i Media. Välj hur den ska användas i jobbkön.</small>
  </>
}
function Effects(){
  const {s,e,edit,changeShot,frame,p}=useStudio()
  const [x,setX]=useState(0),[y,setY]=useState(0),[zoom,setZoom]=useState(1.25)
  if(!s)return null
  const keys=e.keyframes||[],time=round(frame/p.fps)
  return <>
    <Select label="Digital beskärning" options={{'':'Stilla',pan:'Panorering',zoom:'Zoom',tilt:'Tilt',shake:'Handkamera'}} value={s.camera} onChange={camera=>changeShot({camera})}/>
    <details><summary>Kamerans nyckelrutor ({keys.length})</summary><div className="stack">
      <small>Egna nyckelrutor ersätter den digitala kamerarörelsen ovan.</small>
      <Range label="Horisontellt" min={-1} value={x} onChange={setX}/>
      <Range label="Vertikalt" min={-1} value={y} onChange={setY}/>
      <Range label="Zoom" min={1} max={5} value={zoom} onChange={setZoom}/>
      <B i="plus" onClick={()=>edit({keyframes:[...keys.filter(k=>k.time!==time),{time,x,y,zoom}].sort((a,b)=>a.time-b.time)})}>Sätt vid {time} s</B>
      {keys.map((k,i)=><div key={i} className="row"><small className="grow">{k.time} s · {k.x}, {k.y} · {k.zoom}×</small><B i="trash" tip="Ta bort nyckelruta" onClick={()=>edit({keyframes:keys.filter(a=>a!==k)})}/></div>)}
    </div></details>
    <Select label="Effekt" value={e.effect||''} options={{'':'Ingen',mist:'Dimma',rain:'Regn',grain:'Filmkorn',vignette:'Vinjettering'}} onChange={effect=>edit({effect:(effect||undefined) as Edit['effect']})}/>
    <Range label="Styrka" value={e.strength??.4} onChange={strength=>edit({strength})}/>
    <h3>Färg</h3>
    <Range label="Ljusstyrka" min={-1} value={e.brightness??0} onChange={brightness=>edit({brightness})}/>
    <Range label="Kontrast" max={2} value={e.contrast??1} onChange={contrast=>edit({contrast})}/>
    <Range label="Mättnad" max={2} value={e.saturation??1} onChange={saturation=>edit({saturation})}/>
    <B i="undo" onClick={()=>edit({brightness:0,contrast:1,saturation:1,effect:undefined,strength:.4})}>Återställ färg och effekt</B>
    <small>Kör en provrendering nedan för att se ändringar i bilden.</small>
  </>
}
function SoundPanel(){
  const {s,src,e,edit,assets,p,addAudio,update,model,queueJob,changeShot,pick,audioIndex,setAudioIndex,byId,show,now}=useStudio()
  const list=p.audio||[]
  const item=list[audioIndex]
  const [source,setSource]=useState('')
  const a=byId(source)
  function change(patch:Partial<Sound>){update({audio:list.map((v,i)=>i===audioIndex?{...v,...patch}:v)},'sound'+audioIndex+Object.keys(patch)[0])}
  return <>
    {src?.hasAudio&&!s?.locked&&<>
      <h3>Originalljud</h3>
      <Check label="Tyst" value={e.mute} onChange={mute=>edit({mute})}/>
      <Range label="Volym" max={2} value={e.volume??1} onChange={volume=>edit({volume})}/>
    </>}
    <h3>Eget ljud</h3>
    <B i="upload" onClick={()=>pick()}>Importera röst eller musik</B>
    <Select label="Ljudkälla" value={source} options={names(assets.filter(a=>a.kind==='audio'||a.hasAudio))} onChange={setSource}/>
    {a&&<div className="pair"><B i="music" onClick={()=>addAudio(a)}>Musik</B><B i="mic" onClick={()=>addAudio(a,true)}>Röst</B></div>}
    {list.length>0&&<Select label="Redigera spår" options={Object.fromEntries(list.map((v,i)=>[i,uid(i)+' · '+(byId(v.assetId)?.name||'Saknat ljud')]))} value={String(audioIndex)} onChange={v=>setAudioIndex(+v)}/>}
    {item&&<>
      <Select label="Spår" value={item.track} onChange={track=>change({track})} options={{music:'Musik',voice:'Berättare'}}/>
      <div className="pair"><Num label="Placering (s)" value={item.start} onChange={start=>change({start})}/><Num label="Längd (s)" min={.01} value={item.duration} onChange={duration=>change({duration})}/></div>
      <div className="pair"><Num label="Inpunkt (s)" value={item.sourceIn} onChange={sourceIn=>change({sourceIn})}/><Num label="Toning (s)" value={item.fade||0} onChange={fade=>change({fade})}/></div>
      <Range label="Volym" value={item.volume} max={2} onChange={volume=>change({volume})}/>
      <Check label="Tyst" value={item.mute} onChange={mute=>change({mute})}/>
      {item.track==='music'&&<Check label="Sänk musiken under tal" value={item.duck} onChange={duck=>change({duck})}/>}
      <div className="pair"><B disabled={!byId(item.assetId)} i="play" onClick={()=>show(byId(item.assetId)!)}>Lyssna</B><B i="trash" onClick={()=>{update({audio:list.filter((_,i)=>i!==audioIndex)});setAudioIndex(0)}}>Ta bort</B></div>
    </>}
    {s&&!s.locked&&<>
      <Field rows={3} label="Berättarröst på svenska" value={s.narration} onChange={narration=>changeShot({narration})}/>
      <ModelButton model={model('E2')} why={s.narration.trim()?'':'Skriv en replik först.'} onClick={()=>queueJob('tts',{text:s.narration})}>Skapa berättarröst</ModelButton>
    </>}
  </>
}
function TextPanel(){
  const {p,update,now,assets,src,queueJob,model,captionIndex,setCaptionIndex}=useStudio()
  const [source,setSource]=useState(src?.hasAudio?src.id:'')
  const cues=p.captions||[],cue=cues[captionIndex]
  function change(patch:Partial<Caption>){update({captions:cues.map((c,i)=>i===captionIndex?{...c,...patch}:c)},'caption'+captionIndex+Object.keys(patch)[0])}
  function download(vtt:boolean){saveFile(p.title+(vtt?'.vtt':'.srt'),captionsFile(cues,vtt))}
  return <>
    <Select label="Tal till text" value={source} options={names(assets.filter(a=>a.hasAudio||a.kind==='audio'),'Välj ljud eller film')} onChange={setSource}/>
    <ModelButton model={model('E1')} why={source?'':'Välj ett talprov.'} onClick={()=>queueJob('asr',{assetId:source})}>Transkribera</ModelButton>
    <B i="plus" onClick={()=>{update({captions:[...cues,{start:now,end:round(now+2),text:'Ny undertext'}]});setCaptionIndex(cues.length)}}>Lägg till vid spelhuvudet</B>
    {!!cues.length&&<Select label="Undertext" value={String(captionIndex)} onChange={v=>setCaptionIndex(+v)} options={Object.fromEntries(cues.map((c,i)=>[i,clock(c.start)+' · '+c.text]))}/>}
    {cue&&<>
      <Field rows={3} label="Text" value={cue.text} onChange={text=>change({text})}/>
      <div className="pair"><Num label="Start (s)" value={cue.start} max={cue.end-.001} onChange={start=>change({start})}/><Num label="Slut (s)" min={cue.start+.001} value={cue.end} onChange={end=>change({end})}/></div>
      <B i="trash" onClick={()=>{update({captions:cues.filter((_,i)=>i!==captionIndex)});setCaptionIndex(0)}}>Ta bort undertext</B>
    </>}
    <div className="pair"><B disabled={!cues.length} i="download" onClick={()=>download(false)}>SRT</B><B disabled={!cues.length} i="download" onClick={()=>download(true)}>VTT</B></div>
  </>
}

const wardrobe={
  'olive-green field uniform, cotton ripstop, natural folds, realistic collar and chest pockets, no insignia, flags or weapons':'Militäruniform',
  'tailored charcoal wool suit, crisp lapels and white shirt':'Kostym',
  'black tuxedo, satin peak lapels and white dress shirt':'Smoking',
  'quilted navy winter jacket, high insulated collar and matte zipper':'Vinterjacka',
  'historical linen shirt and wool waistcoat, hand stitched hems':'Historiska kläder',
  'medieval plate armour, articulated steel and leather straps':'Medeltida rustning',
  'athletic sportswear, breathable woven fabric with flat seams':'Sportkläder'
}
const settings={
  'Nordic military barracks at dawn, steel lockers, bench and olive duffel bag, muted blue window light':'Militärförläggning',
  'military classroom with rows of plain desks, soft overcast window light':'Militär utbildningslokal',
  'Scandinavian pine forest, mist, diffused natural daylight':'Skog',
  'minimal Nordic office, pale oak desks and soft directional light':'Kontor',
  'stone castle hall with tall arched windows and worn oak benches':'Slott',
  'luxury hotel lobby in pale marble and dark brass, warm ambient light':'Lyxhotell',
  'rain-soaked cyberpunk street at night, reflected cyan signage':'Cyberpunkstad',
  'historical market square with cobbled streets and timber houses':'Historisk stad'
}
function Wardrobe(){
  const {s,assets,changeShot,inspect,pick,frame,byId,show,offset,seek,p}=useStudio()
  const [reference,setReference]=useState('')
  if(!s)return null
  const refs=s.edit?.garmentGuides||[]
  const atFrame=refs.some(g=>g.frame===frame)
  const ref=byId(reference)
  const masked=s.masks?.some(m=>m.layer==='garment'&&!['negative','erase'].includes(m.type))
  return <>
    <Select label="Välj plagg" options={{'':'Egen beskrivning',...wardrobe}} value={Object.hasOwn(wardrobe,s.wardrobe)?s.wardrobe:''} onChange={wardrobe=>changeShot({wardrobe})}/>
    <Field label="Material, snitt och detaljer" value={s.wardrobe} rows={3} onChange={wardrobe=>changeShot({wardrobe})}/>
    <small>Beskrivningen används under Skapa. För en direkt ändring kan du koppla bilder till utvalda rutor.</small>
    <B i="brush" onClick={()=>inspect('Masker')}>{masked?'Justera plaggmask':'Markera plagget först'}</B>
    <h3>Referenser i rörelse · {refs.length} / 8</h3>
    <small>Välj en redigerad bild i samma utsnitt och pose som aktuell ruta. Granska händer och krage. Referenserna följer rörelsen vid rendering.</small>
    <B i="upload" onClick={()=>pick()}>Importera plaggbild</B>
    <Select label="Referens för aktuell ruta" options={names(assets.filter(a=>a.kind==='image'),'Välj redigerad bild')} value={reference} onChange={setReference}/>
    {ref&&<button className="reference" onClick={()=>show(ref)}><Thumb a={ref}/>Granska bilden</button>}
    <B i="check" disabled={!masked||!ref||refs.length>=8&&!atFrame} className="primary" onClick={()=>{
      const garmentGuides=[...refs.filter(g=>g.frame!==frame),{frame,assetId:reference}].sort((a,b)=>a.frame-b.frame)
      changeShot(shotEdit(s,{garmentGuides}))
      setReference('')
    }}>{atFrame?'Ersätt':'Godkänn för'} ruta {frame}</B>
    {refs.map(g=><div key={g.frame} className="row referenceRow">
      <button className="grow" onClick={()=>seek(offset+g.frame/p.fps)}><Thumb a={byId(g.assetId)}/>Ruta {g.frame}</button>
      <B i="trash" tip={'Ta bort referens vid ruta '+g.frame} onClick={()=>changeShot(shotEdit(s,{garmentGuides:refs.filter(a=>a!==g)}))}/>
    </div>)}
    <WardrobeTools/>
  </>
}
function Environment(){
  const {s,changeShot,inspect,pick}=useStudio()
  if(!s)return null
  return <>
    <Select label="Välj miljö" options={{'':'Egen beskrivning',...settings}} value={Object.hasOwn(settings,s.background)?s.background:''} onChange={background=>changeShot({background})}/>
    <Field label="Plats och perspektiv" value={s.background} rows={3} onChange={background=>changeShot({background})}/>
    <Field label="Ljussättning" value={s.lighting} rows={2} onChange={lighting=>changeShot({lighting})}/>
    <B i="ai" onClick={()=>inspect('Skapa')}>Använd beskrivningen i Skapa</B>
    <small>Godkänn en genererad bild som miljö i jobbkön eller importera en bild, film eller färdigrenderad Blender-scen.</small>
    <B i="upload" onClick={()=>pick()}>Importera miljö</B>
    <B i="brush" onClick={()=>inspect('Masker')}>Justera personmask</B>
    <EnvironmentTools/>
  </>
}
function VisualLayers(){
  const {s,e,assets,pick,changeShot,byId,layerIndex,setLayerIndex}=useStudio()
  if(!s)return null
  const items=e.overlays||[]
  const i=Math.max(0,Math.min(layerIndex,items.length-1))
  const item=items[i]
  function set(overlays:Overlay[],selected=i){
    if(!s)return
    changeShot(shotEdit(s,{overlays}))
    setLayerIndex(selected)
  }
  function change(patch:Partial<Overlay>){
    const next={...item,...patch}
    next.x=round(Math.min(next.x,1-next.width))
    next.y=round(Math.min(next.y,1-next.height))
    set(items.map((l,n)=>n===i?next:l))
  }
  return <>
    <h3>Bild och video · {items.length} / 4</h3>
    <small>Översta lagret läggs framför bilden under hela scenen. Spelaren visar placeringen. Provrendera för att se masker, färg och identitetsskydd.</small>
    <B i="upload" onClick={()=>pick()}>Importera till biblioteket</B>
    {items.length<4&&<Select label="Nytt lager" options={names(assets.filter(a=>a.kind!=='audio'),'Välj bild eller video')} value="" onChange={assetId=>{
      if(assetId)set([...items,{assetId,x:.55,y:.05,width:.4,height:.4,opacity:1}],items.length)
    }}/>}
    {items.map((l,n)=><button className="reference" key={n} aria-pressed={i===n} onClick={()=>setLayerIndex(n)}>
      <Thumb a={byId(l.assetId)}/><span>V{n+2} · {byId(l.assetId)?.name||'Saknas'}</span>
    </button>).reverse()}
    {item&&<>
      <div className="pair">
        <B i="up" disabled={i===items.length-1} onClick={()=>set(ordered(items,i,i+1),i+1)}>Framåt</B>
        <B i="down" disabled={!i} onClick={()=>set(ordered(items,i,i-1),i-1)}>Bakåt</B>
      </div>
      <Range label="Bredd" min={.02} value={item.width} onChange={width=>change({width})}/>
      <Range label="Höjd" min={.02} value={item.height} onChange={height=>change({height})}/>
      <Range label="Från vänster" max={round(1-item.width)} value={item.x} onChange={x=>change({x})}/>
      <Range label="Från toppen" max={round(1-item.height)} value={item.y} onChange={y=>change({y})}/>
      <Range label="Opacitet" value={item.opacity} onChange={opacity=>change({opacity})}/>
      <B i="trash" onClick={()=>set(items.filter((_,n)=>n!==i),Math.max(0,i-1))}>Ta bort lager</B>
    </>}
  </>
}
