import {createContext,useContext,useEffect,useRef,useState} from 'react'
import {active,blank,clamp,cut,findShot,fitSize,id,lockMissing,jobName,lengthOf,newShot,ordered,round,type Asset,type Dialog,type Edit,type Job,type Mode,type Project,type Shot,type State,type Tab,type Tool} from './domain'
export const Studio=createContext<ReturnType<typeof useStudioRoot>>(null!)
export const useStudio=()=>useContext(Studio)
let token=''
export async function api<T=unknown>(path:string,body?:unknown):Promise<T>{
  const form=body instanceof FormData
  const headers:Record<string,string>={}
  if(!form&&body!==undefined)headers['Content-Type']='application/json'
  if(token)headers['X-Session']=token
  const r=await fetch('/api/'+path,{method:body===undefined?'GET':'POST',headers,body:form?body:JSON.stringify(body),cache:'no-store'})
  const result=await r.json().catch(()=>({}))
  if(!r.ok)throw Error(typeof result.detail==='string'?result.detail:'Åtgärden misslyckades ('+r.status+'). Kontrollera uppgifterna.')
  return result
}
const initial:State={projects:[],jobs:[],models:[],cacheBytes:0,token:'',settings:{},assets:[]}
export function useStudioRoot(){
  const [state,setState]=useState(initial)
  const [offline,setOffline]=useState(false)
  const [p,setP]=useState<Project>(()=>blank())
  const project=useRef(p)
  const [opened,setOpen]=useState(false)
  const [mode,setMode]=useState<Mode>('edit')
  const [tab,setTab]=useState<Tab>('Klipp')
  const [lib,setLib]=useState<'Scener'|'Media'|'Projekt'>('Scener')
  const [tool,setTool]=useState<Tool>({layer:'person',type:'box',size:2,show:true})
  const [dialog,modal]=useState<Dialog|null>(null)
  const [media,setMedia]=useState<Asset>()
  const [notice,setNotice]=useState('')
  const [problem,setProblem]=useState('')
  const [status,setStatus]=useState('Sparat')
  const [busy,setBusy]=useState('')
  const [pending,setPending]=useState(0)
  const [selected,setSelected]=useState(0)
  const [time,setTime]=useState(0)
  const [playing,setPlaying]=useState(false)
  const [analysisId,setAnalysisId]=useState('')
  const [brief,setBrief]=useState('')
  const [compare,setCompare]=useState<Asset>()
  const [layerIndex,setLayerIndex]=useState(0)
  const [audioIndex,setAudioIndex]=useState(0)
  const [captionIndex,setCaptionIndex]=useState(0)
  const [left,setLeft]=useState(true),[right,setRight]=useState(true)
  const [snap,setSnap]=useState(true)
  const [filePurpose,setFilePurpose]=useState<'import'|'new'|'json'>('import')
  const file=useRef<HTMLInputElement>(null)
  const before=useRef<Project[]>([]),after=useRef<Project[]>([])
  const lastChange=useRef({key:'',t:0})
  const store=useRef({timer:0,revision:0,chain:Promise.resolve(),dirty:false,notice:0,request:0})
  const jobs=state.jobs
  const queue=jobs.filter(active)
  const assets=state.assets
  const byId=(a?:string|null)=>assets.find(x=>x.id===a)
  const model=(a:string)=>state.models.find(m=>m.id===a)
  const index=Math.max(0,Math.min(p.shots.length-1,selected))
  const s=p.shots[index] as Shot|undefined
  const e=s?.edit||{}
  const src=byId(s?.sourceAssetId)
  const total=lengthOf(p.shots),offset=lengthOf(p.shots.slice(0,index))
  const frame=Math.max(0,Math.min(Math.round(time*p.fps),Math.round((s?.duration??0)*p.fps)-1))
  const now=round(offset+time)
  const canUndo=before.current.length>0,canRedo=after.current.length>0
  function notify(message:string){
    clearTimeout(store.current.notice)
    setNotice(message)
    store.current.notice=window.setTimeout(()=>setNotice(''),4200)
  }
  function fail(err:unknown){setProblem(err instanceof Error?err.message:String(err))}
  async function refresh(){
    const seq=++store.current.request
    try{
      const data=await api<State>('state')
      if(seq!==store.current.request)return
      token=data.token;setState(data);setOffline(false)
    }catch{setOffline(true)}
  }
  useEffect(()=>{
    let live=true,t=0
    const poll=async()=>{await refresh();if(live)t=window.setTimeout(poll,document.hidden?6000:jobs.some(active)||dialog==='jobs'?1300:4500)}
    poll()
    return ()=>{live=false;clearTimeout(t)}
  },[jobs.some(active),dialog==='jobs'])
  useEffect(()=>{
    const warn=(event:BeforeUnloadEvent)=>{if(store.current.dirty){event.preventDefault();event.returnValue=true}}
    window.addEventListener('beforeunload',warn);return ()=>window.removeEventListener('beforeunload',warn)
  },[])
  useEffect(()=>{
    document.title=(opened?p.title+' · ':'')+(state.settings?.name||'Filmverkstan')
  },[opened,p.title,state.settings?.name])
  useEffect(()=>{if(compare&&jobs.some(j=>j.result?.assetId===compare.id&&j.kind==='preview'&&j.params?.project?.shots?.[0]?.id!==s?.id))setCompare(undefined)},[s?.id,s?.sourceAssetId,p.projectId])
  useEffect(()=>{if(dialog||mode!=='edit'||!opened)setPlaying(false)},[dialog,mode,opened])
  function save(){
    const a=store.current
    clearTimeout(a.timer)
    if(!a.dirty)return a.chain
    const rev=a.revision,doc=project.current
    a.chain=a.chain.then(async()=>{
      if(!a.dirty||rev!==a.revision)return
      try{
        await api('projects',doc)
        if(a.revision===rev){
          a.dirty=false;setStatus('Sparat')
          setState(prev=>({...prev,projects:[doc,...prev.projects.filter(d=>d.projectId!==doc.projectId)]}))
        }
      }catch(error){if(a.revision===rev){setStatus('Spara igen');fail(error)}}
    })
    return a.chain
  }
  function commit(doc:Project){
    const a=store.current
    a.dirty=true;a.revision++
    project.current=doc;setP(doc)
    setStatus('Sparar…');clearTimeout(a.timer)
    a.timer=window.setTimeout(save,520)
  }
  function update(patch:Partial<Project>,key=''){
    const current=project.current
    const t=Date.now(),last=lastChange.current
    if(!key||key!==last.key||t-last.t>700)before.current=[...before.current.slice(-59),current]
    lastChange.current={key,t};after.current=[]
    commit({...current,...patch})
  }
  function changeShot(patch:Partial<Shot>,pos=index){
    if(!project.current.shots[pos])return
    const key=Object.keys(patch)[0]
    update({shots:project.current.shots.map((q,i)=>i===pos?{...q,...patch}:q)},key==='masks'||key==='locked'?'':pos+'-'+(key==='edit'?Object.keys(patch.edit||{}).join():key))
  }
  function edit(patch:Partial<Edit>){changeShot({edit:{...project.current.shots[index]?.edit,...patch}})}
  function undo(redo=false){
    const from=redo?after:before,to=redo?before:after
    const next=from.current.pop()
    if(next){
      to.current.push(project.current);lastChange.current.key=''
      commit(next);setPlaying(false)
      setTime(t=>Math.min(t,Math.max(0,(next.shots[index]?.duration||0)-1/next.fps)))
      notify(redo?'Ändringen är återställd.':'Ändringen har ångrats.')
    }
  }
  function close(){modal(null)}
  async function open(doc:Project,mode:Mode='edit',write=false){
    await save()
    if(store.current.dirty)return
    before.current=[];after.current=[];lastChange.current.key=''
    project.current=doc;setP(doc);setMode(mode);setOpen(true);setTime(0);setSelected(0);setPlaying(false);setBrief('');setAnalysisId('');setCompare(undefined);setTab('Klipp')
    setLib(doc.shots.length?'Scener':'Media');setLeft(true);setRight(true);setAudioIndex(0);setCaptionIndex(0);setProblem('');close()
    if(write){commit(doc);await save()}
  }
  async function home(){
    await save()
    if(!store.current.dirty){setOpen(false);close();refresh()}
  }
  function show(a:Asset){setMedia(a);modal('media')}
  function select(i:number,t=0){if(i!==index){setCompare(undefined);setAnalysisId('')}setPlaying(false);setSelected(i);setTime(t)}
  function seek(t:number){
    const at=findShot(p,clamp(t,0,Math.max(0,total-1/p.fps)))
    select(at.index,round(Math.round(at.time*p.fps)/p.fps))
  }
  function inspect(next:Tab){setTab(next);setRight(true);setMode('edit');if(next==='Masker'){setCompare(undefined);setPlaying(false)}}
  function move(from:number,to:number){
    if(to<0||to>=p.shots.length)return
    update({shots:ordered(p.shots,from,to)});select(to)
  }
  function insert(item=newShot(),pos=p.shots.length){
    setAnalysisId('')
    const shots=p.shots.slice()
    shots.splice(pos,0,item);update({shots});select(pos)
  }
  function duplicate(){if(s)insert({...s,id:id(),locked:false},index+1)}
  function remove(){if(s&&!s.locked){update({shots:p.shots.filter((_,i)=>i!==index)});select(Math.max(0,index-1))}}
  function split(how:'in'|'out'|'split'='split'){
    if(!s||s.locked||!frame||frame>=Math.round(s.duration*p.fps))return
    const t=frame/p.fps
    const shots=p.shots.slice()
    const l=cut(s,0,t,p.fps),r=cut(s,t,s.duration,p.fps)
    shots.splice(index,1,...(how==='split'?[l,{...r,id:id()}]:[how==='in'?r:l]))
    update({shots});select(index+(how==='split'?1:0))
  }
  function addAudio(a:Asset,voice=false,start=now){
    const audio=p.audio||[]
    update({audio:[...audio,{assetId:a.id,track:voice?'voice':'music',start,sourceIn:0,duration:a.duration||Math.max(1,total-start),volume:1}]})
    setAudioIndex(audio.length);inspect('Ljud')
  }
  function addAsset(a:Asset){
    if(a.kind==='audio')addAudio(a)
    else insert(newShot(a))
    close()
  }
  function pick(purpose:'import'|'json'|'new'='import'){
    setFilePurpose(purpose)
    if(!file.current)return
    file.current.accept=purpose==='json'?'.json':'.mov,.mp4,.m4v,.webm,.png,.jpeg,.jpg,.bmp,.webp,.mp3,.m4a,.wav'
    file.current.multiple=purpose!=='json';file.current.value='';file.current.click()
  }
  async function upload(f:File){
    const form=new FormData()
    form.append('file',f)
    const a=await api<Asset>('assets',form)
    setState(prev=>({...prev,assets:[a,...prev.assets.filter(x=>x.id!==a.id)]}))
    return a
  }
  async function files(list:File[],purpose=filePurpose){
    if(!list.length||busy)return
    try{
      if(purpose==='json'||list[0].name.toLowerCase().endsWith('.json')){
        if(list[0].size>20*1024*1024)throw Error('JSON-filen överstiger 20 MiB.')
        const doc=await api<Project>('import',JSON.parse((await list[0].text()).replace(/^\uFEFF/,'')))
        await open(doc,'story');refresh();return
      }
      const result:Asset[]=[]
      for(const [i,f] of list.entries()){
        setBusy('Importerar '+(i+1)+' av '+list.length+' · '+f.name)
        result.push(await upload(f))
      }
      const visuals=result.filter(a=>a.kind!=='audio').map(newShot)
      const first=result.find(a=>a.kind!=='audio')
      const aspectRatio=first&&first.width<first.height?'9:16':first&&first.width===first.height?'1:1':'16:9'
      const sounds=result.filter(a=>a.kind==='audio').map(a=>({track:'music' as const,assetId:a.id,start:0,sourceIn:0,duration:a.duration||4,volume:1}))
      if(!opened||purpose==='new'){
        await open({...blank(result[0].name.replace(/\.[^.]+$/,'')||'Ny film'),aspectRatio,shots:visuals,audio:sounds},'edit',true)
      }else if(!project.current.shots.length){
        update({shots:visuals,audio:[...(project.current.audio||[]),...sounds]})
      }
      setLib('Media');setLeft(true)
      if(first?.kind==='video')setAnalysisId('')
      const warnings=result.flatMap(a=>a.warnings??[])
      if(warnings.length)setProblem(warnings.join(' · '))
      else notify('Importerade '+result.length+' filer. Originalen är bevarade.')
    }catch(error){fail(error)}
    finally{setBusy('');refresh()}
  }
  async function queueJob(kind:string,params:Record<string,unknown>,shotId=s?.id,silent=false){
    setPending(x=>x+1)
    try{
      const job=await api<Job>('jobs',{kind,params})
      try{localStorage.setItem('film-target-'+job.id,JSON.stringify({p:p.projectId,s:shotId,offset,now}))}catch{/* Session utan webblagring */}
      setState(prev=>({...prev,jobs:[job,...prev.jobs.filter(x=>x.id!==job.id)]}))
      if(!silent){modal('jobs');notify((jobName[kind]||kind)+' ligger i kön.')}
      return job
    }catch(error){fail(error)}
    finally{setPending(x=>Math.max(0,x-1))}
  }
  function preview(duration?:number){
    if(!s)return
    if(lockMissing(s)){fail('Rita ett skydd i Masker innan du använder Identity Lock.');inspect('Masker');return}
    const single=duration===1/p.fps
    const start=single?time:duration?Math.min(time,Math.max(0,s.duration-duration)):0
    const shot=start>0?cut(s,start,s.duration,p.fps):s
    const [width,height]=fitSize(p,360)
    const end=offset+start
    const audio=(p.audio||[]).filter(a=>a.start+a.duration>end&&a.start<offset+s.duration).map(a=>({...a,start:Math.max(0,a.start-end),sourceIn:a.sourceIn+Math.max(0,end-a.start),duration:Math.min(shot.duration,a.duration-Math.max(0,end-a.start))}))
    const captions=(p.captions||[]).filter(c=>c.end>end&&c.start<offset+s.duration).map(c=>({...c,start:Math.max(0,c.start-end),end:Math.min(shot.duration,c.end-end)}))
    queueJob('preview',{project:{...p,shots:[shot],audio,captions},width,height,fit:'contain',burn:true,seconds:duration?Math.min(duration,shot.duration):shot.duration})
  }
  async function post(path:string,body:unknown={}){
    try{await api(path,body);await refresh();return true}catch(error){fail(error);return false}
  }
  return {state,layerIndex,setLayerIndex,analysisId,setAnalysisId,brief,setBrief,opened,p,s,e,src,mode,setMode,tab,inspect,lib,setLib,tool,setTool,dialog,modal,close,media,notice,notify,problem,setProblem,fail,status,busy,pending,index,time,setTime,setSelected,playing,setPlaying,compare,setCompare,audioIndex,setAudioIndex,captionIndex,setCaptionIndex,left,right,setLeft,setRight,snap,setSnap,file,queue,jobs,assets,byId,model,total,offset,frame,now,canUndo,canRedo,refresh,save,update,changeShot,edit,undo,open,home,show,select,seek,move,insert,duplicate,remove,split,addAudio,addAsset,pick,upload,files,queueJob,preview,post,offline}
}
