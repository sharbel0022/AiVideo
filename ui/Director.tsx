import {useEffect,useRef,useState} from 'react'
import {active,clock,suggestions,id,jobName,round,type Job,type Asset} from './domain'
import {B,Check,Field,I,Modal,Num,Select,Thumb} from './widgets'
import {api,useStudio} from './store'
import {names} from './Inspector'

type Provider='codex'|'offline'|'api'
type Capabilities={
  model:string,offline:boolean,codex:boolean,chatgpt:boolean,api:boolean,cliVersion:string,
  estimateUsd:number|null,projectUsd:number|null,maxCalls:number|null,imageGeneration:boolean
}
type Request={
  provider:Provider,prompt:string,projectId:string,assetId?:string,analysisId?:string,
  maxUsd?:number,review:boolean
}
type Approval={kind:'direct',params:Request}|{kind:'codex_image',params:{selfTest:true}|{prompt:string}}
const artifact=(j:Job,name:string)=>'/api/artifacts/'+j.id+'/'+name
const providers={codex:'Codex · ChatGPT',offline:'Offline · Lokal mall',api:'OpenAI API · Betalning'}
const stamp=(j:Job)=>new Date(j.created*1000).toLocaleTimeString('sv')
const findings:Record<string,string>={poseShift:'Kroppsförskjutning (% av diagonal)',handShift:'Handförskjutning (% av diagonal)',faceMae:'Ansiktsskillnad',lightJump:'Ljushopp',residual:'Rörelserest',peakCell:'Lokal skillnad'}
const planDocs={analysis:'Analys',scene_plan:'Scener',wardrobe_plan:'Kläder',lighting_plan:'Ljus',camera_plan:'Kamera',quality_plan:'Kvalitet'}
function capabilities(v:unknown):Capabilities{
  if(!v||typeof v!=='object')throw Error('Modellstatus saknas.')
  const read=(k:string):unknown=>Reflect.get(v,k)
  const numeric=(k:string)=>{const a=read(k);return typeof a==='number'&&Number.isFinite(a)&&a>0?a:null}
  const string=(k:string)=>{const a=read(k);return typeof a==='string'?a:''}
  return {model:string('model'),offline:read('offline')!==false,codex:read('codex')===true,
    chatgpt:read('chatgpt')===true,api:read('api')===true,cliVersion:string('cliVersion'),
    estimateUsd:numeric('estimateUsd'),projectUsd:numeric('projectUsd'),maxCalls:numeric('maxCalls'),
    imageGeneration:read('imageGeneration')===true}
}

export function JobLinks({job}:{job:Job}){
  if(job.status!=='done')return null
  const files=job.kind==='direct'?planDocs:{analysis:'Analys'}
  return <div className="row wrap downloads">
    {Object.entries(files).map(([file,label])=><a download key={file} href={artifact(job,file+'.json')}><I n="download" size={14}/>{label}</a>)}
    {job.kind!=='direct'&&<a download href={artifact(job,'measurements.jsonl')}><I n="download" size={14}/>Mätvärden per ruta</a>}
    {job.kind==='inspect'&&<a download href={artifact(job,'comparison.mp4')}><I n="film" size={14}/>Jämförelsefilm</a>}
  </div>
}
function Task({job}:{job:Job}){
  const {post}=useStudio()
  return <div className="task stack tight">
    <div className="row"><strong className="grow">{jobName[job.kind]}</strong>
      {active(job)&&<B i="close" onClick={()=>post('jobs/'+job.id+'/cancel')}>Avbryt</B>}
    </div>
    <small role="status" className={job.status==='failed'?'warning':''}>{job.message}</small>
    {active(job)&&<progress aria-label="Jobbförlopp" value={job.progress} max={1}/>}
  </div>
}

function MaskSuggestions({job}:{job:Job}){
  const {s,p,index,changeShot,select,inspect,tool,setTool,notify}=useStudio()
  const hints=job.result?.analysis?.maskHints
  if(!hints?.length)return null
  const proposed=suggestions(s,job.params.assetId,p.fps,hints)
  function apply(){
    if(!s||!proposed.length)return
    changeShot({masks:[...s.masks||[],...proposed]})
    setTool({...tool,layer:proposed[0].layer,show:true})
    select(index,proposed[0].frame/p.fps)
    inspect('Masker')
    notify('Kontrollera och justera rutorna före export. Ctrl+Z ångrar förslagen.')
  }
  return <section className="lockGroup stack">
    <strong>Förslag till skyddsmasker</strong>
    {proposed.length?<><small>Scen {index+1} · {proposed.filter(m=>m.layer==='face').length} ansiktsrutor och {proposed.filter(m=>m.layer==='hands').length} handrutor. Befintliga markeringar behålls. Kontrollera varje förslag och interpoleringen.</small>
      <B i="brush" onClick={apply}>Lägg till förslag för granskning</B></>:
      <small>Välj en olåst scen från samma film i originalhastighet. Redan markerade rutor och tider utanför scenen hoppas över.</small>}
  </section>
}

function AnalysisPanel({job,asset}:{job?:Job,asset?:Asset}){
  const {show,byId}=useStudio()
  const a=job?.result?.analysis
  const sheet=byId(job?.result?.assetId)
  const [view,setView]=useState('sheet')
  if(!job||!a)return <section className="screening empty">
    {asset?<video controls preload="metadata" key={asset.id} src={asset.url} aria-label="Källfilm"/>:<I n="film" size={48}/>}
    {job?<Task job={job}/>:<><h2>{asset?'Välj ett analysintervall':'Från idé till inspelningsplan'}</h2>
      <p>{asset?'Välj två sekunder för ett första lokalt prov.':'Skriv en idé eller välj ett klipp för att granska bildrutor och planera scener.'}</p></>}
  </section>
  const inspection=job.kind==='inspect'
  return <section className="screening scroll stack">
    <div className="row wrap">
      <h2 className="grow">{inspection?'Original och resultat':'Kontaktkarta'}</h2>
      {inspection&&<B i="film" aria-pressed={view==='film'} onClick={()=>setView(view==='film'?'sheet':'film')}>{view==='film'?'Visa bildrutor':'Spela jämförelse'}</B>}
      {sheet&&<B i="maximize" tip="Förstora kontaktkarta" onClick={()=>show(sheet)}/>}
    </div>
    <small>Analys {stamp(job)} · {asset?.name} · Från {round(a.sourceIn)} s{inspection?' · Resultat '+(byId(job.params.referenceId)?.name||'saknas'):''}</small>
    {inspection&&view==='film'?<video controls preload="metadata" src={artifact(job,'comparison.mp4')} aria-label="Jämförelsefilm"/>:
      <img className="sheet" alt={inspection?'Tidskodade bildpar för granskning':'Tidskodade referensbilder ur källfilmen'} src={artifact(job,'sheet.jpg')}/>}
    <MaskSuggestions job={job}/>
    <div className="measurements">
      <div><small>Bildyta</small><strong>{a.width} × {a.height}</strong></div>
      <div><small>Källa</small><strong>{round(a.fps)} fps</strong></div>
      <div><small>Analyserat</small><strong>{round(a.seconds)} s</strong></div>
      <div><small>{inspection?'Att granska':'Scenbyten'}</small><strong>{inspection?a.findings:a.cutCount??a.cuts?.length}</strong></div>
    </div>
    <small>{a.hdr?'HDR':'SDR'} · {a.rotation}° · {a.vfr?'Variabel bildfrekvens':'Fast bildfrekvens'} · {a.audio?'Med ljud':'Utan ljud'} · {a.frames} analyserade rutor</small>
    {!inspection&&<small>Ansikte i {a.faceSamples} prov · Pose i {a.poseSamples??0} prov · Rörelse {a.motionPx} px i analysbilden {a.cuts?.length?'· Klipp vid '+a.cuts.slice(0,12).join(' s, ')+' s':''}</small>}
    {inspection&&<small>Skillnad efter rörelsekompensation {a.meanResidual??'ej mätt'} · Ljudförskjutning {a.audioOffsetMs==null?'ej mätt':a.audioOffsetMs+' ms'}</small>}
    {a.warnings?.map(w=><p key={w} className="warning">{w}</p>)}
    {inspection&&<p>Avsiktliga ändringar kan ge utslag. Granska händer, ansikte och tyg i rörelse även när mätningen saknar avvikelser.</p>}
    {!!a.issues?.length&&<details open><summary>Kontrollpunkter · {a.issues.length}</summary>
      <table><thead><tr><th>Ruta</th><th>Tid</th><th>Signal</th><th>Värde</th></tr></thead>
        <tbody>{a.issues.slice(0,40).map((issue,i)=><tr key={i}><td>{issue.frame}</td><td>{issue.time} s</td><td title={issue.code}>{findings[issue.code]||issue.code}</td><td>{issue.value}</td></tr>)}</tbody>
      </table>
      {a.findings>a.issues.length&&<small>Visar {a.issues.length} av {a.findings}. Hämta analysen för alla berörda segment.</small>}
    </details>}
    <JobLinks job={job}/>
  </section>
}

function Materials({selected,assetId,setAsset,setJob}:{selected?:Job,assetId:string,setAsset:(v:string)=>void,setJob:(v:string)=>void}){
  const {assets,jobs,mode,queueJob,pending,pick,s,byId}=useStudio()
  const quality=mode==='quality'
  const asset=byId(assetId)
  const videos=assets.filter(a=>a.kind==='video')
  const [edited,setEdited]=useState<string>(selected?.params.referenceId||'')
  const [begin,setBegin]=useState<number>(assetId===s?.sourceAssetId?s?.sourceIn||0:0)
  const history=jobs.filter(j=>j.kind===(quality?'inspect':'analyze')&&j.params.assetId===assetId)
  const current=history.find(active)
  const blocked=!!pending||!!current||!asset||begin>=asset.duration||quality&&(!edited||edited===assetId)
  async function analyze(short:boolean){
    const params={assetId,sourceIn:begin,seconds:short?Math.min(2,(asset?.duration||0)-begin):undefined,referenceId:quality?edited:undefined}
    const job=await queueJob(quality?'inspect':'analyze',params,s?.id,true)
    if(job)setJob(job.id)
  }
  return <aside className="scroll stack scriptPanel">
    <span className="eyebrow"><I n={quality?'compare':'film'}/>{quality?'Kvalitetskontroll':'Material'}</span>
    <Select label="Originalvideo" value={assetId} onChange={setAsset} options={names(videos,quality?'Välj film':'Endast idé')}/>
    {quality&&<Select label="Redigerad video" value={edited} onChange={v=>{
      setEdited(v)
      const preview=jobs.find(j=>j.kind==='preview'&&j.result?.assetId===v)?.params.project?.shots?.[0]
      if(preview?.sourceAssetId===assetId)setBegin(preview.sourceIn)
    }} options={names(videos.filter(a=>a.id!==assetId),'Välj resultat')}/>}
    <B i="upload" onClick={()=>pick()}>Importera media</B>
    {asset&&<>
      <Num label="Inpunkt i originalet (s)" max={asset.duration} value={begin} onChange={setBegin}/>
      <div className="pair"><B onClick={()=>analyze(true)} disabled={blocked}>Testa 2 s</B><B onClick={()=>analyze(false)} disabled={blocked}>{quality?'Jämför':'Analysera'}</B></div>
      <small>Testet täcker högst två sekunder. Hela analysen börjar vid inpunkten.{quality?' Resultatet jämförs från start.':''}</small>
      {current&&<Task job={current}/>}
      {!!history.length&&<h3>Senaste analyser</h3>}
      {history.filter(j=>!active(j)).map(j=><button className="take" key={j.id} aria-pressed={j.id===selected?.id} onClick={()=>{setJob(j.id);setEdited(j.params.referenceId||'');setBegin(j.params.sourceIn||0)}}>
        <Thumb a={byId(j.result?.assetId)}/><span className="grow">
          <strong>{stamp(j)} · {j.result?.analysis?.seconds??j.params.seconds??'–'} s</strong>
          <small>{j.status==='done'?(quality?byId(j.params.referenceId)?.name:'Från '+clock(j.params.sourceIn||0)):j.message}</small>
        </span>
      </button>)}
    </>}
  </aside>
}

function ConfirmTransfer({intent,close,send}:{intent:Approval,close:()=>void,send:()=>Promise<void>}){
  const {pending}=useStudio()
  const params=intent.params
  const analysisId=intent.kind==='direct'?intent.params.analysisId:undefined
  const charge=intent.kind==='direct'&&intent.params.provider==='api'
  const [meta,setMeta]=useState('')
  const [loaded,setLoaded]=useState(false)
  const [problem,setProblem]=useState('')
  const [checked,check]=useState(false)
  const sending=useRef(false)
  useEffect(()=>{
    if(analysisId)api('director/transfer/'+analysisId).then(data=>setMeta(JSON.stringify(data,null,2))).catch(()=>setProblem('Metadata kunde inte läsas. Kör om analysen.'))
  },[analysisId])
  return <Modal title="Granska överföring till OpenAI" wide close={close}>
    <p>Filmverkstan lägger till fasta modellinstruktioner för uppgiften och anger svarsformatet.</p>
    <p>{charge?'OpenAI API kan debitera upp till '+intent.params.maxUsd+' USD.':'Codex använder din ChatGPT-kvot.'} Inga originalfiler eller ljudklipp skickas.</p>
    <h3>{intent.kind==='direct'?'Din instruktion till Astra':'Bildinstruktion'}</h3>
    <pre dir="auto">{'prompt' in params?params.prompt:'A single bright red matte sphere centered on a pure white seamless background, filling the central half of a square composition. No lettering or other objects.'}</pre>
    {analysisId&&<>
      <h3>Kontaktkarta och tekniska uppgifter</h3>
      <img className="transferSheet" src={'/api/artifacts/'+analysisId+'/sheet.jpg'} alt="Den kontaktkarta som ska skickas" onLoad={()=>setLoaded(true)} onError={()=>setProblem('Kartan saknas. Kör om analysen.')}/>
      <pre>{meta||'Hämtar uppgifter…'}</pre>
    </>}
    {problem&&<p className="warning" role="alert">{problem}</p>}
    <Check value={checked} onChange={check} label={charge?'Jag godkänner denna överföring och API-kostnaden upp till angivet tak.':'Jag godkänner denna överföring och användning av min Codex-kvot.'}/>
    <div className="row"><B onClick={close}>Tillbaka</B><span className="grow"/>
      <B i="upload" className="primary" disabled={!checked||!!problem||!!pending||!!analysisId&&(!loaded||!meta)} onClick={async()=>{
        if(sending.current)return
        sending.current=true
        await send()
        close()
      }}>{charge?'Godkänn och betala':'Skicka med Codex'}</B></div>
  </Modal>
}

function Brief({selected,needsSheet}:{selected?:Job,needsSheet:boolean}){
  const {p,mode,jobs,pending,queueJob,brief,setBrief,s,open,modal}=useStudio()
  const quality=mode==='quality'
  const [caps,setCaps]=useState<Capabilities>()
  const [error,setError]=useState('')
  const [choice,choose]=useState<Provider>()
  const [max,setMax]=useState('')
  const [intent,confirm]=useState<Approval>()
  const probe=jobs.find(j=>j.kind==='codex_image')
  useEffect(()=>{
    let live=true
    api('director').then(capabilities).then(data=>{if(live){setCaps(data);setError('')}})
      .catch(()=>{if(live)setError('Modellstatus saknas. Lokal mall fungerar fortfarande.')})
    return ()=>{live=false}
  },[probe?.status])
  const subscription=!!caps&&!caps.offline&&caps.codex&&caps.chatgpt
  const provider=choice||(subscription?'codex':'offline')
  const report=selected?.status==='done'?selected:undefined
  const paid=provider==='api'
  const latest=jobs.find(j=>j.kind==='direct'&&j.params.projectId===p.projectId&&!!j.params.review===quality&&j.params.analysisId===report?.id)
  const result=latest?.result
  const reason=provider==='codex'&&!subscription?'Kontrollera Codex, ChatGPT-inloggning och offlineläge.':
    paid&&(!caps?.api||caps.offline||!caps.estimateUsd)?'API är avstängt eller saknar kostnadsgränser på servern.':
    paid&&(!Number.isFinite(+max)||+max<(caps?.estimateUsd||0)||+max>(caps?.projectUsd||0))?'Ange ett tak mellan reservationen och projektbudgeten.':
    !brief.trim()?'Beskriv filmen eller vad du vill granska.':
    (quality||needsSheet)&&!report?'Välj en slutförd analys först.':''
  function plan(){
    const params:Request={provider,prompt:brief,projectId:p.projectId,assetId:report?.params.assetId,analysisId:report?.id,maxUsd:paid?+max:undefined,review:quality}
    if(provider==='offline')queueJob('direct',{...params,approved:false},s?.id,true)
    else confirm({kind:'direct',params})
  }
  return <aside className="scroll stack scriptPanel">
    <span className="eyebrow"><I n="ai"/>{quality?'Visuell granskning':'Regi'}</span>
    <Field label={quality?'Granskningsuppdrag':'Din filmidé'} rows={5} max={16000}
      hint={quality?'Granska händer, maskkanter och flimmer i uniformen…':'En kort film om första morgonen på en militärförläggning…'} value={brief} onChange={setBrief}/>
    <Select label="Driftläge" value={provider} options={providers} onChange={choose}/>
    {error&&<small className="warning">{error}</small>}
    {provider==='offline'?<small>En regelstyrd mall skapas lokalt utan Astra. Ingen extern överföring.</small>:
      <small>{caps?.model||'Astra'} · {paid?'Responses API':(caps?.cliVersion||'Codex CLI')} · {report?'Instruktion, kontaktkarta och metadata':'Enbart din instruktion'}</small>}
    {paid&&caps?.api&&<>
      <small>Reservation {caps.estimateUsd} USD per körning · Projektbudget {caps.projectUsd} USD · Högst {caps.maxCalls} anrop</small>
      <label className="field">Kostnadstak för körningen (USD)<input type="number" step="any" min="0" value={max} onChange={e=>setMax(e.target.value)}/></label>
    </>}
    <B i={provider==='offline'?'story':'right'} className="primary" disabled={!caps&&!error||!!reason||!!pending||!!latest&&active(latest)} onClick={plan}>{provider==='offline'?'Skapa lokal plan':'Granska överföring'}</B>
    {reason&&<small className="warning">{reason}</small>}
    {latest&&<Task job={latest}/>}
    {latest&&result?.plan&&<div className="stack plan">
      <strong>{result.plan.title}</strong>
      <small>{result.provider==='offline'?'Lokal mall':result.provider==='api'?'OpenAI API':'Codex'}{result.cached?' · Från cache':''}{result.reservedUsd?' · Reserverat '+result.reservedUsd+' USD':''}</small><p>{quality?result.plan.quality:result.plan.synopsis}</p>
      <details><summary>Risker och redigering</summary><p>{result.plan.risks}</p><p>{result.plan.edit_notes}</p></details>
      <details><summary>Scenlista · {result.plan.scenes.length}</summary>{result.plan.scenes.map((scene,i)=><div className="takePlan" key={i}>
        <small>{i+1} · {scene.source==='original'?'Inspelning':'Komplettering'} · {round(scene.duration)} s</small>
        <p dir="auto">{scene.action}</p>
        {scene.sound&&<small>Ljud · {scene.sound}</small>}
      </div>)}</details>
      <JobLinks job={latest}/>
      {result.project&&<B i="story" onClick={()=>open({...result.project!,projectId:id()},'story',true)}>Öppna som nytt projekt</B>}
    </div>}
    {!quality&&<details>
      <summary>Referensbild med Codex</summary>
      <div className="stack"><small>{caps?.imageGeneration?'Skapa en referens från din filmidé. Endast text skickas.':'Verifiera bildverktyget med en röd sfär. Du kan också importera en egen referens under Skapa.'}</small>
        <B disabled={!subscription||!!pending||!!probe&&active(probe)||!!caps?.imageGeneration&&!brief.trim()} onClick={()=>confirm({kind:'codex_image',params:caps?.imageGeneration?{prompt:brief}:{selfTest:true}})}>{caps?.imageGeneration?'Granska bildinstruktion':'Granska funktionsprov'}</B>
        {probe&&<Task job={probe}/>}
      </div>
    </details>}
    <B i="queue" onClick={()=>modal('jobs')}>Alla resultat i jobbkön</B>
    {intent&&<ConfirmTransfer intent={intent} close={()=>confirm(undefined)} send={async()=>{
      await queueJob(intent.kind,{...intent.params,approved:true},s?.id,true)
    }}/>}
  </aside>
}

export function Director(){
  const {jobs,analysisId,setAnalysisId,src,byId,mode}=useStudio()
  const kind=mode==='quality'?'inspect':'analyze'
  const chosen=jobs.find(j=>j.id===analysisId&&j.kind===kind)
  const [choice,setChoice]=useState<string>()
  const assetId:string=chosen?.params.assetId??choice??(src?.kind==='video'?src.id:'')
  const report=chosen||jobs.find(j=>j.kind===kind&&j.params.assetId===assetId)
  return <main className="director">
    <Materials key={kind+assetId} selected={report} assetId={assetId} setJob={setAnalysisId}
      setAsset={v=>{setChoice(v);setAnalysisId('')}}/>
    <AnalysisPanel key={report?.id||kind} job={report} asset={byId(assetId)}/>
    <Brief selected={report} needsSheet={!!assetId}/>
  </main>
}
