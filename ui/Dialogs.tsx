import {useEffect,useState} from 'react'
import {active,attach,lockMissing,missingRefs,blank,clock,fitSize,id,jobName,lengthOf,modelId,round,saveFile,size,uid,type Asset,type Job,type Project} from './domain'
import {B,Check,Field,I,Modal,Num,Select,Thumb} from './widgets'
import {api,useStudio} from './store'
import {names} from './Inspector'
import {JobLinks} from './Director'
const aspect={'16:9':'16:9 · Liggande','9:16':'9:16 · Stående','1:1':'1:1 · Kvadrat'}
function Format({doc,change}:{doc:Project,change:(p:Partial<Project>)=>void}){
  return <div className="pair"><Select label="Bildformat" value={doc.aspectRatio} options={aspect} onChange={aspectRatio=>change({aspectRatio})}/>
    <Select label="Bildfrekvens" value={String(doc.fps)} options={['24','25','30']} onChange={v=>{
      const fps=Number(v) as Project['fps']
      change({fps,shots:doc.shots.map(s=>({...s,
        masks:s.masks?.map(m=>({...m,frame:Math.round(m.frame/doc.fps*fps)})),
        edit:s.edit?.garmentGuides?{...s.edit,garmentGuides:s.edit.garmentGuides.map(g=>({...g,frame:Math.min(Math.max(0,Math.round(s.duration*fps)-1),Math.round(g.frame/doc.fps*fps))}))}:s.edit
      }))})
    }}/></div>
}
function ProjectDialog({fresh}:{fresh:boolean}){
  const {p,open,update,close,pick,fail,mode,save,assets,busy}=useStudio()
  const [doc,setDoc]=useState<Project>(()=>fresh?blank():p)
  const [versions,setVersions]=useState<{revision:number,created:number,title:string}[]>([])
  const path='projects/'+p.projectId+'/versions'
  useEffect(()=>{if(!fresh)save().then(()=>api<typeof versions>(path)).then(setVersions).catch(fail)},[])
  const change=(patch:Partial<Project>)=>setDoc({...doc,...patch})
  const valid=!!doc.title.trim()
  const missing=missingRefs(doc,assets)
  const duplicate=(d:Project)=>open({...d,projectId:id(),title:d.title.slice(0,229)+' · Kopia'},mode,true)
  return <>
    <Field label="Projektnamn" value={doc.title} onChange={title=>change({title})} max={240}/>
    <Format doc={doc} change={change}/>
    {!!missing.length&&<>
      <h3 className="warning">Återanslut saknade filer</h3>
      <B i="upload" disabled={!!busy} onClick={()=>pick('import')}>{busy||'Importera media'}</B>
      {missing.map(([id,type])=><Select key={id} label={'Saknat ID · '+id} value="" options={names(assets.filter(a=>type==='audio'?a.kind==='audio'||a.hasAudio:type==='image'?a.kind==='image':a.kind!=='audio'),'Välj ersättning')} onChange={v=>{
        const next=assets.find(a=>a.id===v)
        if(next)setDoc(attach(doc,id,next))
      }}/>)}
      <small>Granska tid och maskpositioner efter filbytet.</small>
    </>}
    <B i="check" className="primary" disabled={!valid} onClick={()=>{if(fresh)open(doc,'edit',true);else{update(doc);close()}}}>{fresh?'Skapa projekt':'Spara ändringar'}</B>
    {!fresh&&<B i="copy" disabled={!valid} onClick={()=>duplicate(doc)}>Duplicera projekt</B>}
    <div className="row wrap">
      <B i="upload" onClick={()=>pick('json')}>Importera Astra-JSON</B>
      {!fresh&&<B i="download" onClick={()=>saveFile(doc.title+'.json',JSON.stringify(doc,null,2))}>Spara JSON</B>}
    </div>
    {!!versions.length&&<details><summary>Versionshistorik · öppna som kopia</summary>
      {versions.map(v=><button className="version" key={v.revision} onClick={()=>api<Project>(path+'/'+v.revision).then(duplicate).catch(fail)}>v{v.revision} · {new Date(v.created*1000).toLocaleString('sv')} · {v.title}</button>)}
    </details>}
  </>
}
function Export(){
  const {p,total,byId,queueJob,pending,assets}=useStudio()
  const [doc,set]=useState(p)
  const [target,setTarget]=useState('720'),[fit,setFit]=useState('contain'),[burn,setBurn]=useState(true)
  const [w,setW]=useState(1280),[h,setH]=useState(720)
  const [width,height]=target==='custom'?[w,h]:fitSize(doc,+target)
  const missing=p.shots.filter(s=>!byId(s.sourceAssetId)).length
  const invalid=doc.shots.findIndex(lockMissing)
  const duplicate=doc.shots.findIndex(s=>s.edit?.garmentGuides?.some((g,i,list)=>list.some((item,n)=>n!==i&&g.frame===item.frame)))
  const reason=invalid>=0?'Scen '+(invalid+1)+' behöver en skyddsmask för Identity Lock.':duplicate>=0?'Två plaggreferenser hamnar i samma ruta i scen '+(duplicate+1)+'. Justera bildfrekvensen.':missingRefs(p,assets).length?'Återanslut saknade filer i Projektinställningar.':!total?'Lägg till ett klipp först.':missing?missing+' scener behöver en källfil. Välj under Klipp.':width%2||height%2||width*height>16777216?'Välj jämna sidor och högst 16 megapixel.':''
  const sources=[...new Set(p.shots.map(s=>byId(s.sourceAssetId)).filter(a=>a?.width).map(a=>a!.width+' × '+a!.height))]
  const smaller=p.shots.some(s=>{const a=byId(s.sourceAssetId);return a&&(fit==='contain'?a.width<width&&a.height<height:a.width<width||a.height<height)})
  return <>
    <strong dir="auto">{p.title} · {clock(total,p.fps)}</strong>
    <Format doc={doc} change={patch=>set({...doc,...patch})}/>
    <Select label="Exportprofil" options={{360:'Preview · 360p, högst två sekunder',720:'Balanced · 720p',1080:'Cinema · 1080p',custom:'Egen storlek'}} value={target} onChange={setTarget}/>
    {target==='custom'&&<div className="pair"><Num label="Bredd (px)" min={16} max={8192} step={2} value={w} onChange={setW}/><Num label="Höjd (px)" min={16} max={8192} step={2} value={h} onChange={setH}/></div>}
    <Select label="Bildanpassning" options={{contain:'Utfyllnad',cover:'Beskär till format',stretch:'Sträck ut'}} value={fit} onChange={setFit}/>
    <Check value={burn} onChange={setBurn} label="Bränn in undertexter"/>
    <small>Scenkällor före skalning · {sources.join(', ')||'saknas'}. Profilen styr exporten. Bildmodeller körs separat.</small>
    <p>{width} × {height} · {doc.fps} fps · H.264 / AAC · MP4</p>
    {smaller&&<small>Uppskalning av mindre källor kan ge mjukare detaljer.</small>}
    {reason&&<p className="warning">{reason}</p>}
    <B i="download" className="primary" disabled={!!reason||!!pending} onClick={()=>queueJob('export',{project:doc,width,height,fit,burn,seconds:target==='360'?Math.min(total,2):undefined})}>{target==='360'?'Exportera prov':'Exportera MP4'}</B>
  </>
}
function Settings(){
  const {state,post,notify,close,queue}=useStudio()
  const [name,set]=useState(state.settings.name||'Filmverkstan')
  return <>
    <Field label="Studions namn" value={name} onChange={set} max={80}/>
    <B i="check" className="primary" disabled={!name.trim()} onClick={async()=>{if(await post('settings',{name})){close();notify('Studions namn har sparats.')}}}>Spara namn</B>
    <h3>Renderingscache · {size(state.cacheBytes)}</h3>
    <small>Enbart återskapningsbara filer rensas. Projekt, modeller, importer och exporter sparas.</small>
    <B disabled={!!queue.length||!state.cacheBytes} i="trash" onClick={async()=>{if(confirm('Rensa '+size(state.cacheBytes)+' mellanresultat?')&&await post('cache/clear')){close();notify('Cachen har rensats.')}}}>Töm cache</B>
    <Report/>
  </>
}
export function Report(){return <a target="_blank" rel="noopener" href="/reports/latest.html"><I n="file"/>Testrapport</a>}
function Models(){
  const {state,queueJob,pending,queue}=useStudio()
  return <>
    <div className="row"><p className="grow">Installation och reparation kan kräva internet.</p><Report/></div>
    {!state.models?.length&&<p>Ingen modellinformation tillgänglig. Kör start.cmd --doctor.</p>}
    {state.models?.map(m=><div className="row lineItem" key={m.id}>
      <strong className="identifier">{m.id}</strong>
      <div className="grow stack tight"><strong>{m.name}</strong><small>{size(m.size)} · {m.license}</small><small>{m.message}</small></div>
      <span className={m.ready?'success':'warning'}>{m.id==='G'&&!m.ready?'Ej tillgänglig':m.ready?'Redo':m.installed?'Ej klar':'Saknas'}</span>
      {m.id==='G'&&!m.ready?<B disabled title={m.message} i="lock">Installation spärrad</B>:<B disabled={!!pending||queue.some(j=>j.params.modelId===m.id)} onClick={()=>queueJob('repair',{modelId:m.id})}>{m.installed?'Reparera':'Installera'}</B>}
    </div>)}
  </>
}
function Download({a}:{a:Asset}){
  const {post}=useStudio()
  return <>
    <a className="button" download href={'/api/assets/'+a.id+'/download'}><I n="download"/>Hämta fil</a>
    <B i="folder" onClick={()=>post('open-folder',{assetId:a.id})}>Öppna mapp</B>
  </>
}
function ResourceMeter(){
  const {state}=useStudio()
  const hw=state.hardware
  if(!hw)return null
  return <section className="pair meter" aria-label="Systemanvändning">
    {([['RAM',hw.ramUsed,hw.ramTotal],['VRAM',hw.vramUsed,hw.vramTotal]] as const).map(([label,used,total])=>
      <div key={label} className="stack tight">
        <small>{label} · {total&&used!=null?size(used)+' / '+size(total):'Mätning saknas'}</small>
        {!!total&&used!=null&&<progress aria-label={label} max={total} value={used}/>}
      </div>)}
  </section>
}
function Estimate({job}:{job:Job}){
  const [start]=useState(()=>({time:Date.now(),progress:job.progress}))
  const elapsed=(Date.now()-start.time)/1000
  const difference=job.progress-start.progress
  if(elapsed<4||difference<.01||job.progress>.99)return null
  return <small>Uppskattad tid kvar från observerad takt · {clock(Math.ceil((1-job.progress)*elapsed/difference))}</small>
}
function JobCard({j}:{j:Job}){
  const {p,s,opened,setAnalysisId,post,model,select,setMode,inspect,update,changeShot,close,byId,show,addAudio,addAsset,open,setCompare,setCaptionIndex}=useStudio()
  const r=j.result||{},a=byId(r.assetId),params=j.params||{},states={running:'Pågår',queued:'I kö',cancelled:'Avbrutet',done:'Klart',failed:'Misslyckat'}
  const external=j.kind==='codex_image'||j.kind==='direct'&&params.provider!=='offline'
  const analysis=j.kind==='inspect'||j.kind==='analyze'
  const cmd=(action:string)=>post('jobs/'+j.id+'/'+action)
  let target:{p?:string,s?:string,offset?:number,now?:number}={}
  try{target=JSON.parse(localStorage.getItem('film-target-'+j.id)||'{}')}catch{}
  const match=opened&&(!target.p||target.p===p.projectId)
  const shotId=target.s||params.shot?.id||(j.kind==='preview'&&params.project?.shots?.[0]?.id)||s?.id
  const index=p.shots.findIndex(q=>q.id===shotId)
  const shot=p.shots[index]
  const apply=match&&shot&&!shot.locked
  const compared=match&&shot&&a&&['preview','vace'].includes(j.kind)
  const useStory=()=>{
    const result=r.project!
    if(!opened||result.projectId!==p.projectId){open({...result,projectId:id()},'story',true);return}
    if(params.shotId){
      const i=p.shots.findIndex(q=>q.id===params.shotId),q=result.shots.find(a=>a.id===params.shotId)
      if(!q||i<0||p.shots[i].locked)return
      const {action,background,wardrobe,lighting,camera,dialogue,narration,prompt}=q
      changeShot({action,background,wardrobe,lighting,camera,dialogue,narration,prompt},i)
      select(i)
    }else{
      const locked=p.shots.filter(q=>q.locked)
      const shots=result.shots.filter(q=>!locked.some(x=>x.id===q.id))
      p.shots.forEach((q,i)=>{if(q.locked)shots.splice(i,0,q)})
      update({shots,summary:result.summary,title:result.title,characters:result.characters,locations:result.locations})
      select(0)
    }
    setMode('story');close()
  }
  function applyMasks(){
    const first=Math.min(params.from,params.to),last=Math.max(params.from,params.to)
    const slice=r.masks!.filter(m=>m.frame>=first&&m.frame<=last)
    const affected=new Set(slice.map(m=>m.layer))
    const untouched=(shot.masks||[]).filter(m=>m.frame<first||m.frame>last||!affected.has(m.layer))
    changeShot({masks:[...untouched,...slice]},index);select(index,params.from/p.fps);inspect('Masker');close()
  }
  const metrics=r.metrics??{}
  const wall=Number(metrics.wallSeconds??metrics.elapsedSeconds??metrics.seconds)
  const memory=Number(metrics.systemPeakVRAM??metrics.peakVRAM)
  const worker=Number(metrics.workerPeakRSS??metrics.peakWorkersRSS)
  const facts=[wall>0&&wall.toLocaleString('sv',{maximumFractionDigits:2})+' s',memory>0&&'VRAM i systemet '+size(memory),worker>0&&'Arbetarens RAM '+size(worker)].filter(Boolean)
  return <article className="job stack">
    <div className="row">
      <strong>{jobName[j.kind]||j.kind}{apply&&j.kind!=='export'&&j.kind!=='story'&&!analysis&&j.kind!=='direct'?' · Scen '+uid(index):''}</strong>
      <span className={j.status==='done'?'success':j.status==='failed'?'warning':'muted'}>{states[j.status]}</span>
      <span className="grow"/>
      {j.status==='queued'&&<><B i="up" tip="Prioritera upp" onClick={()=>cmd('up')}/><B i="down" tip="Prioritera ned" onClick={()=>cmd('down')}/></>}
      {active(j)?<B i="close" onClick={()=>cmd('cancel')}>Avbryt</B>:j.status!=='done'&&!external&&<B i="play" onClick={()=>cmd('resume')}>Återuppta</B>}
    </div>
    {j.status==='running'&&<Estimate job={j}/>}
    {external&&<small>{params.provider==='api'?'OpenAI API · Tak '+params.maxUsd+' USD':'Codex · ChatGPT'}{j.status==='cancelled'||j.status==='failed'?' · Kontrollera användningen innan du godkänner ett nytt jobb.':''}</small>}
    {active(j)&&<progress max={1} value={j.progress} aria-label="Förlopp"/>}
    <small>{new Date(j.created*1000).toLocaleTimeString('sv')} · {model(modelId[j.kind])?.name} {params.seed!=null?' · seed '+params.seed:''} {active(j)?Math.round(j.progress*100)+'% · ':''}{j.message}</small>
    {!!facts.length&&<small>{facts.join(' · ')}</small>}
    {Number(metrics.lockedSegments)>0&&<div className="lockGroup">
      <strong>Identity Lock · {Number(metrics.lockedSegments)} segment</strong>
      <small>Största skillnad före kodning {String(metrics.maxProtectedDifference??'ej mätt')} · Högsta medelfel i ljusstyrka efter kodning {String(metrics.worstProtectedFrameLumaMAE??'ej mätt')} · Omförsök {Number(metrics.qualityRetries)||0}</small>
      {Number(metrics.qualityFindingsTotal)>0&&<small className="warning">Se Mätningar för omkodade segment och rutor att kontrollera.</small>}
    </div>}
    {(analysis||j.kind==='direct')&&<JobLinks job={j}/>}
    {analysis&&opened&&j.status==='done'&&<B i="search" onClick={()=>{setAnalysisId(j.id);setMode(j.kind==='inspect'?'quality':'director');close()}}>Granska analys</B>}
    {a&&<>
      <div className="row"><button className="row previewLink" title="Granska" onClick={()=>show(a)}><Thumb a={a}/><I n="play"/>{a.name}</button><small>{a.width?a.width+' × '+a.height+' · ':''}{size(a.size)}{a.duration?' · '+round(a.duration)+' s':''}</small></div>
      <div className="row wrap">
        <Download a={a}/>
        {compared&&<B i="compare" onClick={()=>{select(index,Math.max(0,(params.project?.shots?.[0]?.sourceIn||0)-shot.sourceIn));setMode('edit');setCompare(a);close()}}>Jämför</B>}
        {opened&&a.kind==='audio'&&<B i="mic" onClick={()=>{addAudio(a,true,target.offset??0);close()}}>Lägg på berättarspår</B>}
        {apply&&a.kind==='image'&&!analysis&&!params.selfTest&&<>
          <B i="check" onClick={()=>{changeShot({referenceIds:[a.id,...shot.referenceIds.filter(k=>k!==a.id)]},index);select(index);inspect('Skapa');close()}}>Godkänn referens</B>
          <B i="image" onClick={()=>{changeShot({edit:{...shot.edit,backgroundId:a.id}},index);select(index);inspect('Masker');close()}}>Använd som miljö</B>
        </>}
        {apply&&j.kind==='vace'&&<B onClick={()=>{changeShot({edit:{...shot.edit,color:'',garmentId:a.id}},index);select(index);inspect('Masker');close()}}>Använd som plagg</B>}
        {apply&&['t2v','i2v','image'].includes(j.kind)&&<B i="check" onClick={()=>{changeShot({sourceAssetId:a.id,sourceType:a.kind==='image'?'image':'video',sourceIn:0,masks:[],edit:{}},index);select(index);inspect('Klipp');close()}}>Använd som källa</B>}
      </div>
      {j.kind==='vace'&&shot&&a.duration<shot.duration-1/p.fps&&<small className="warning">Testklippet täcker inte hela scenen. Generera hela längden före slutexport.</small>}
    </>}
    {r.text&&<p dir="auto">{r.text}</p>}
    {r.masks?.length&&apply?<B i="brush" onClick={applyMasks}>Använd spårning · ruta {params.from}–{params.to}</B>:null}
    {r.plan&&<details><summary>Regi och kvalitetsplan</summary><p>{r.plan.synopsis}</p><p>{r.plan.risks}</p><p>{r.plan.quality}</p></details>}
    {r.project&&<>
      <details><summary>{r.project.title} · {r.project.shots.length} scener</summary>{r.project.shots.map((q,i)=><p key={q.id} dir="auto">{i+1}. {q.action}</p>)}</details>
      {j.kind==='direct'?<B i="story" onClick={()=>open({...r.project!,projectId:id()},'story',true)}>Öppna som nytt projekt</B>:<B i="check" disabled={!!params.shotId&&match&&!apply} onClick={useStory}>{match?params.shotId?'Använd ny scen':'Ersätt olåsta scener':'Öppna som nytt projekt'}</B>}
    </>}
    {r.segments?.length&&match?<B i="text" onClick={()=>{
      const start=target.offset||0,sourceIn=params.assetId===shot?.sourceAssetId?shot.sourceIn:0
      const lines=r.segments!.map(c=>({...c,start:Math.max(0,c.start-sourceIn)+start,end:c.end-sourceIn+start})).filter(c=>c.end>c.start)
      update({captions:[...(p.captions||[]),...lines]});setCaptionIndex(p.captions?.length||0);inspect('Text');close()
    }}>Lägg till {r.segments.length} undertexter</B>:null}
    {Object.keys(metrics).length>0&&<details><summary>Mätningar</summary><pre>{JSON.stringify(metrics,null,2)}</pre></details>}
  </article>
}
function Media({a}:{a:Asset}){
  const {opened,addAsset}=useStudio()
  return <>
    {a.kind==='image'?<img className="mediaView" src={a.url} alt={a.name}/>:a.kind==='video'?<video className="mediaView" controls autoPlay playsInline src={a.url}/>:<audio src={a.url} controls autoPlay/>}
    <div className="row wrap"><small>{a.width?a.width+' × '+a.height+' · ':''}{size(a.size)} · {clock(a.duration)}</small><span className="grow"/><Download a={a}/>{opened&&<B i="plus" onClick={()=>addAsset(a)}>Lägg till i filmen</B>}</div>
  </>
}
export function Dialogs(){
  const {dialog,close,media,jobs,problem,setProblem}=useStudio()
  if(!dialog)return null
  const titles={jobs:'Jobbkö',export:'Exportera film',models:'Lokala modeller',settings:'Studioinställningar',new:'Nytt projekt',save:'Projektinställningar',media:media?.name||'Media',help:'Kortkommandon'}
  return <Modal title={titles[dialog]} close={close} wide={['jobs','media','models'].includes(dialog)}>
    {!!problem&&<div className="row warning" role="alert">{problem}<B i="close" tip="Stäng meddelande" onClick={()=>setProblem('')}/></div>}
    {(dialog==='jobs'||dialog==='models')&&<ResourceMeter/>}
    {dialog==='jobs'?jobs.length?jobs.map(j=><JobCard key={j.id} j={j}/>):<p>Kön är tom. Dina genereringar och exporter visas här.</p>
    :dialog==='models'?<Models/>:dialog==='settings'?<Settings/>:dialog==='export'?<Export/>:dialog==='media'&&media?<Media a={media}/>
    :dialog==='help'?<><p>Mellanslag · Spela eller pausa</p><p>Pil vänster / höger · Stega en bildruta</p><p>Ctrl + Z / Ctrl + Y · Ångra eller gör om</p><p>Ctrl + S · Spara projekt</p><p>I maskvyn flyttar du markören med piltangenterna. Tryck Enter för att börja och avsluta ett drag. Högerklick ger ett negativt klick.</p><p>Spelaren visar källbilden. Testa ändringar med 1 bild, 2 s eller Hela och öppna Jämför i jobbkön.</p></>
    :<ProjectDialog fresh={dialog==='new'}/>}
  </Modal>
}
