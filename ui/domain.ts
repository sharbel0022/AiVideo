export type XY=[number,number]
export type Overlay={assetId:string,x:number,y:number,width:number,height:number,opacity:number}
export type Guide={assetId:string,frame:number}
export type Mask={frame:number,layer:keyof typeof layers,type:'box'|'brush'|'positive'|'negative'|'erase'|'polygon',points:XY[],radius:number}
export type Edit={followCamera?:boolean,identityLock?:boolean,overlays?:Overlay[],garmentGuides?:Guide[],backgroundId?:string,garmentId?:string,color?:string,margin?:number,feather?:number,blur?:number,shadow?:boolean,match?:boolean,spill?:number,loop?:'loop'|'freeze'|'reverse',effect?:''|'rain'|'mist'|'grain'|'vignette',strength?:number,brightness?:number,contrast?:number,saturation?:number,volume?:number,mute?:boolean,fade?:number,transition?:number,speed?:number,endSpeed?:number,keyframes?:{time:number,x:number,y:number,zoom:number}[]}
export type Shot={id:string,duration:number,sourceType:'text'|'video'|'image'|'masked'|'i2v',sourceAssetId:string|null,sourceIn:number,action:string,dialogue:string,narration:string,wardrobe:string,background:string,camera:string,lighting:string,prompt:string,referenceIds:string[],seed:number,locked?:boolean,masks?:Mask[],edit?:Edit}
export type Sound={assetId:string,track:'music'|'voice',start:number,sourceIn:number,duration:number,volume:number,mute?:boolean,fade?:number,duck?:boolean}
export type Caption={start:number,end:number,text:string}
export type Project={version:1,projectId:string,title:string,language:'sv'|'ar'|'en',aspectRatio:'16:9'|'9:16'|'1:1',fps:24|25|30,characters:string[],locations:string[],style:string,missingAssets?:string[],summary?:string,shots:Shot[],audio?:Sound[],captions?:Caption[]}
export type Asset={id:string,name:string,kind:'video'|'audio'|'image',url:string,thumb:string,duration:number,width:number,height:number,fps:number,hasAudio:boolean,warnings?:string[],size?:number}
export type Model={id:string,name:string,installed:boolean,ready:boolean,size:number,license:string,message:string}
export type MaskHint=Omit<Mask,'frame'|'layer'|'type'>&{time:number,layer:'face'|'hands',type:'box'}
export type Analysis={
  maskHints?:MaskHint[],
  width:number,height:number,fps:number,duration:number,rotation:number,hdr:boolean,vfr:boolean,
  audio:boolean,sourceIn:number,seconds:number,sampleFps:number,frames:number,times:number[],
  cuts:number[],motionPx:number,faceSamples:number,poseSamples?:number,cutCount?:number,findings:number,
  issues:{code:string,frame:number,time:number,value:number}[],audioOffsetMs:number|null,
  meanResidual:number|null,warnings:string[]
}
export type Plan={
  title:string,synopsis:string,continuity:string,risks:string,edit_notes:string,quality:string,
  scenes:{source:'original'|'insert',action:string,duration:number,sound:string,transition:string}[]
}
export type Hardware={ramUsed:number,ramTotal:number,vramUsed:number,vramTotal:number}
export type Job={id:string,kind:string,progress:number,status:'queued'|'running'|'done'|'failed'|'cancelled',message:string,params:Record<string,any>,result?:{analysis?:Analysis,plan?:Plan,cached?:boolean,reservedUsd?:number,provider?:string,assetId?:string,project?:Project,text?:string,segments?:Caption[],masks?:Mask[],riskFrames?:number[],metrics?:Record<string,unknown>},created:number}
export type State={hardware?:Hardware,token:string,demoError?:string,projects:Project[],assets:Asset[],jobs:Job[],models:Model[],cacheBytes:number,settings:{name?:string}}
export type Mode='edit'|'story'|'director'|'quality'
export type Tab='Lager'|'Garderob'|'Miljö'|'Klipp'|'Masker'|'Skapa'|'Effekter'|'Ljud'|'Text'
export type Dialog='models'|'jobs'|'export'|'settings'|'new'|'save'|'media'|'help'
export type Tool={layer:Mask['layer'],type:Mask['type'],size:number,show:boolean}
export const jobName:Record<string,string>={direct:'Regiplan',codex_image:'Codex-bild',analyze:'Videoanalys',inspect:'Kvalitetskontroll',export:'Export',preview:'Förhandsvisning',track:'Följ rörelse',sam:'AI-mask',image:'Referensbild',t2v:'Text till video',i2v:'Bild till video',vace:'Plaggbyte',story:'Manus',tts:'Berättarröst',asr:'Transkribering',repair:'Reparation'}
export const modelId:Record<string,string>={story:'D',vace:'B',image:'C',sam:'A',i2v:'F',t2v:'F',tts:'E2',asr:'E1'}
export const layers={person:'Person',garment:'Plagg',protect:'Skydda',face:'Ansikte',hair:'Hår',hands:'Händer',skin:'Hud',foreground_objects:'Förgrund',background:'Bakgrund'}
export const colors:Record<Mask['layer'],string>={person:'#4de3d5',garment:'#f7af48',protect:'#ee89c9',face:'#f9a2a3',hair:'#85c9ff',hands:'#c7a6ff',skin:'#ffd287',foreground_objects:'#9be896',background:'#a5b0ff'}
export function suggestions(shot:Shot|undefined,assetId:string,fps:number,hints:MaskHint[]):Mask[]{
  if(!shot||shot.locked||!assetId||shot.sourceAssetId!==assetId||
    (shot.edit?.speed??1)!==1||(shot.edit?.endSpeed??1)!==1)return []
  const occupied=new Set(shot.masks?.map(m=>m.layer+'-'+m.frame))
  const limit=Math.round(shot.duration*fps)
  const result:Mask[]=[]
  for(const {time,...stroke} of hints){
    if(time<shot.sourceIn||time>=shot.sourceIn+shot.duration)continue
    const frame=Math.round((time-shot.sourceIn)*fps)
    if(frame>=limit||occupied.has(stroke.layer+'-'+frame))continue
    result.push({...stroke,frame})
  }
  return result
}
export function protectedMask(m:Mask){
  return !['erase','negative'].includes(m.type)&&!['garment','background','person'].includes(m.layer)
}
export function lockMissing(s:Shot){
  return !!s.edit?.identityLock&&!s.masks?.some(protectedMask)
}
export function referencesInEdit(e?:Edit){
  return [...(e?.overlays||[]),...(e?.garmentGuides||[])].map(item=>item.assetId)
}
export function shotEdit(s:Shot,patch:Partial<Edit>){
  const edit={...s.edit,...patch}
  const referenceIds=[...new Set([...s.referenceIds,...referencesInEdit(edit)])]
  return {edit,referenceIds}
}
export const recipes:Record<string,string>={
  'Filmisk realism':'cinematic realism, natural texture, soft directional light, delicate film grain, realistic motion, 35mm film',
  'Historiskt drama':'historical drama, period detail, candlelight and cool window light, rich fabric textures, subtle haze',
  'Modern reklam':'premium commercial, precise art direction, clean geometry, controlled highlights, rich contrast',
  'Nattstad':'urban night, neon reflections, rain-slick streets, deep indigo shadows, cinematic tungsten highlights',
  'Dokumentär':'observational documentary, natural ambient light, unposed human gestures, restrained color',
  'Illustration':'hand-painted illustration, layered gouache, expressive shapes, tactile paper texture, soft edges'
}
export const cameras:Record<string,string>={'Åkning':'slow forward dolly shot','Cirkelrörelse':'smooth arc shot around the subject','Vidvinkel':'wide angle lens, deep perspective','Porträtt':'intimate portrait, 85mm lens','Kort skärpedjup':'shallow depth of field, soft bokeh'}
export const clamp=(n:number,min:number,max:number)=>Math.max(min,Math.min(max,n))
export const id=()=>crypto.randomUUID()
export const round=(n:number)=>Math.round(n*1e5)/1e5
export const lengthOf=(shots:Shot[])=>round(shots.reduce((a,b)=>a+b.duration,0))
export const titleOf=(shot:Shot,index:number)=>shot?.action||'Scen '+(index+1)
export const uid=(index:number)=>String(index+1).padStart(2,'0')
export function clock(time=0,fps=0){
  const secs=Math.max(0,Number(time)||0)
  const n=Math.floor(secs*(fps||1)+1e-5), s=Math.floor(n/(fps||1))
  const p=(n:number)=>String(n).padStart(2,'0')
  return (s>=3600?p(Math.floor(s/3600))+':':'')+p(Math.floor(s/60)%60)+':'+p(s%60)+(fps?':'+p(n%fps):'')
}
export function size(bytes=0){
  const n=Math.max(0,Math.min(3,Math.floor(Math.log(bytes||1)/Math.log(1024))))
  return (bytes/1024**n).toLocaleString('sv',{maximumFractionDigits:1})+' '+['B','KiB','MiB','GiB'][n]
}
export const blank=(title='Namnlös film'):Project=>({version:1,projectId:id(),title,language:'sv',aspectRatio:'16:9',fps:25,characters:[],locations:[],style:'Filmisk realism',shots:[],audio:[],captions:[]})
export const newShot=(asset?:Asset):Shot=>({id:id(),duration:asset?.duration||4,sourceType:asset?.kind==='image'?'image':asset?'video':'text',sourceAssetId:asset?.id??null,sourceIn:0,action:asset?.name||'',dialogue:'',narration:'',wardrobe:'',background:'',camera:'',lighting:'',prompt:'',referenceIds:[],seed:Math.floor(Math.random()*1e8),masks:[],edit:{}})
export function ordered<T>(items:T[],from:number,to:number){
  const result=items.slice()
  if(from>=0&&from<items.length&&to>=0&&to<items.length) result.splice(to,0,result.splice(from,1)[0])
  return result
}
export function frameMasks(masks:Mask[]=[],frame:number){
  const result:Mask[]=[]
  for(const layer of Object.keys(layers)){
    const list=masks.filter(m=>m.layer===layer)
    if(!list.length) continue
    let lo=-Infinity,hi=Infinity
    for(const m of list){
      if(m.frame<=frame) lo=Math.max(lo,m.frame)
      if(m.frame>=frame) hi=Math.min(hi,m.frame)
    }
    if(!isFinite(lo))lo=hi
    if(!isFinite(hi))hi=lo
    const a=list.filter(m=>m.frame===lo),b=list.filter(m=>m.frame===hi)
    const t=hi===lo?0:(frame-lo)/(hi-lo)
    if(a.length!==b.length){
      result.push(...(t<0.5?a:b).map(m=>({...m,frame})))
      continue
    }
    a.forEach((v,i)=>{
      const w=b[i]
      if(t===0||v.type!==w.type||v.points.length!==w.points.length){result.push({...t<.5?v:w,frame});return}
      result.push({...v,frame,points:v.points.map(([x,y],j)=>[x*(1-t)+t*w.points[j][0],y*(1-t)+t*w.points[j][1]])})
    })
  }
  return result
}
export function sourceTime(shot:Shot,t:number){
  const a=shot.edit?.speed??1,b=shot.edit?.endSpeed??a
  return shot.sourceIn+t*(a+(b-a)*t/Math.max(shot.duration,.001)/2)
}
export function cut(shot:Shot,from:number,to:number,fps:number):Shot{
  const start=Math.round(from*fps),end=Math.round(to*fps)
  const masks=shot.masks||[],active=masks.filter(m=>m.frame>start&&m.frame<end-1)
  const edit={...shot.edit}
  if(edit.speed||edit.endSpeed){
    const a=edit.speed||1,b=edit.endSpeed||a
    edit.speed=a+(b-a)*from/shot.duration
    edit.endSpeed=a+(b-a)*to/shot.duration
  }
  if(edit.garmentGuides)edit.garmentGuides=edit.garmentGuides.filter(g=>g.frame>=start&&g.frame<end).map(g=>({...g,frame:g.frame-start}))
  if(edit.keyframes)edit.keyframes=edit.keyframes.filter(k=>k.time>=from&&k.time<to).map(k=>({...k,time:round(k.time-from)}))
  return {...shot,sourceIn:round(sourceTime(shot,from)),duration:round(to-from),edit,masks:[...frameMasks(masks,start),...active,...(end-start>1?frameMasks(masks,end-1):[])].map(m=>({...m,frame:m.frame-start}))}
}
export function captionsFile(cues:Caption[],vtt:boolean){
  const code=(n:number)=>new Date(Math.round(n*1000)).toISOString().slice(11,23).replace('.',vtt?'.':',')
  return (vtt?'WEBVTT\n\n':'')+cues.slice().sort((a,b)=>a.start-b.start).map((c,i)=>(i+1)+'\n'+code(c.start)+' --> '+code(c.end)+'\n'+c.text.trim()+'\n').join('\n')
}
export function saveFile(name:string,data:string){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([data],{type:'text/plain;charset=utf-8'}))
  a.download=name
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),10000)
}
export function promptFor(p:Project,s:Shot,recipe:string){
  return [s.prompt||s.action,s.wardrobe,s.background,s.lighting,cameras[s.camera]||s.camera,recipe||p.style].filter(Boolean).join(', ')
}
export function fitSize(p:Project,short:number):[number,number]{
  const long=2*Math.round(short*8/9)
  return p.aspectRatio==='16:9'?[long,short]:p.aspectRatio==='9:16'?[short,long]:[short,short]
}
export function missingRefs(p:Project,assets:Asset[]){
  const ready=new Set(assets.map(a=>a.id))
  const ids=new Map<string,'audio'|'visual'|'image'>()
  const check=(id:string|null|undefined,type:'audio'|'visual'|'image')=>{
    if(id&&!ready.has(id))ids.set(id,type)
  }
  for(const s of p.shots){
    check(s.sourceAssetId,'visual')
    check(s.edit?.backgroundId,'visual')
    check(s.edit?.garmentId,'visual')
    const layered=referencesInEdit(s.edit)
    s.referenceIds.forEach(id=>check(id,layered.includes(id)?'visual':'image'))
    s.edit?.garmentGuides?.forEach(g=>check(g.assetId,'image'))
  }
  for(const a of p.audio||[])check(a.assetId,'audio')
  return Array.from(ids.entries())
}
export function attach(p:Project,from:string,a:Asset){
  const key=(value?:string|null)=>value===from?a.id:value
  return {...p,missingAssets:undefined,audio:p.audio?.map(item=>item.assetId===from?{...item,assetId:a.id}:item),
    shots:p.shots.map(s=>({...s,sourceAssetId:key(s.sourceAssetId)??null,
      sourceType:s.sourceAssetId!==from?s.sourceType:a.kind==='image'?'image' as const:'video' as const,
      referenceIds:[...new Set(s.referenceIds.map(v=>key(v)!))],
      edit:s.edit?{...s.edit,
        overlays:s.edit.overlays?.map(layer=>({...layer,assetId:key(layer.assetId)!})),
        garmentGuides:s.edit.garmentGuides?.map(g=>({...g,assetId:key(g.assetId)!})),backgroundId:key(s.edit.backgroundId)??undefined,garmentId:key(s.edit.garmentId)??undefined}:undefined}))}
}
export function active(job:Job){return job.status==='running'||job.status==='queued'}
export const findShot=(p:Project,time:number)=>{
  let start=0
  for(let i=0;i<p.shots.length;i++){
    if(start+p.shots[i].duration>time+1e-6||i===p.shots.length-1)return {index:i,time:Math.max(0,time-start)}
    start+=p.shots[i].duration
  }
  return {index:0,time:0}
}
