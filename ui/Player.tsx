import {useEffect,useLayoutEffect,useRef,useState} from 'react'
import {clamp,clock,colors,findShot,frameMasks,layers,round,sourceTime,type Asset,type Mask,type XY} from './domain'
import {B,I} from './widgets'
import {useStudio} from './store'

function Paint(){
  const {s,src,frame,tool,changeShot,setPlaying}=useStudio()
  const ref=useRef<HTMLCanvasElement>(null)
  const [stroke,setStroke]=useState<Mask|null>(null)
  const [cursor,setCursor]=useState<XY>([.5,.5])
  const [focused,focus]=useState(false)
  const masks=s?.masks||[]
  function add(next:Mask){
    if(s?.locked)return
    const base=masks.some(m=>m.layer===next.layer&&m.frame===next.frame)||next.type==='box'?[]:frameMasks(masks,next.frame).filter(m=>m.layer===next.layer)
    changeShot({masks:[...masks,...base,next]})
  }
  function point(ev:React.PointerEvent<HTMLCanvasElement>):XY{
    const b=ev.currentTarget.getBoundingClientRect()
    return [clamp((ev.clientX-b.left)/b.width,0,1),clamp((ev.clientY-b.top)/b.height,0,1)]
  }
  function start(pt:XY,negative=false){
    setPlaying(false);setCursor(pt)
    const m:Mask={frame,layer:tool.layer,type:negative?'negative':tool.type,points:[pt],radius:tool.size/100}
    if(m.type==='positive'||m.type==='negative')add(m)
    else setStroke(m)
  }
  function move(pt:XY){
    setCursor(pt)
    if(!stroke)return
    const points=stroke.type==='box'?[stroke.points[0],pt]:[...stroke.points,pt]
    if(points.length<=20000)setStroke({...stroke,points})
  }
  function end(){
    if(!stroke)return
    if(stroke.type!=='box'||stroke.points.length>=2)add(stroke)
    setStroke(null)
  }
  useLayoutEffect(()=>{
    const canvas=ref.current
    if(!canvas||!src)return
    const g=canvas.getContext('2d')!
    const w=canvas.width=1100,h=canvas.height=Math.round(w*(src.height||9)/(src.width||16))
    const marks=frameMasks(masks,frame)
    if(stroke)marks.push(stroke)
    if(tool.show){
      for(const [key,color] of Object.entries(colors)){
        const layer=marks.filter(m=>m.layer===key)
        if(!layer.length)continue
        const part=document.createElement('canvas')
        part.width=w;part.height=h
        const c=part.getContext('2d')!
        for(const m of layer){
          const [x,y]=m.points[0]
          c.fillStyle=c.strokeStyle=color
          c.globalCompositeOperation=m.type==='erase'||m.type==='negative'?'destination-out':'source-over'
          c.lineWidth=Math.max(1,m.radius*w*2);c.lineCap='round';c.lineJoin='round'
          if(m.type==='box'){
            const [a,b]=m.points.at(-1)!
            c.fillRect(x*w,y*h,(a-x)*w,(b-y)*h)
          }else if(m.points.length===1){
            c.beginPath();c.arc(x*w,y*h,Math.max(3,m.radius*w),0,2*Math.PI);c.fill()
          }else{
            c.beginPath()
            m.points.forEach(([a,b])=>c.lineTo(a*w,b*h))
            if(m.type==='polygon')c.fill()
            else c.stroke()
          }
        }
        g.globalAlpha=.5;g.drawImage(part,0,0);g.globalAlpha=1
        for(const m of layer.filter(m=>m.type==='negative'||m.type==='positive')){
          const [x,y]=m.points[0]
          g.fillStyle=m.type==='negative'?'#fa6d73':'#101418'
          g.strokeStyle='white';g.lineWidth=2;g.beginPath();g.arc(x*w,y*h,10,0,Math.PI*2);g.fill();g.stroke()
          g.beginPath();g.moveTo(x*w-5,y*h);g.lineTo(x*w+5,y*h)
          if(m.type==='positive'){g.moveTo(x*w,y*h-5);g.lineTo(x*w,y*h+5)}g.stroke()
        }
      }
    }
    if(focused){
      g.strokeStyle='white';g.lineWidth=2;g.beginPath();g.arc(cursor[0]*w,cursor[1]*h,Math.max(4,w*tool.size/100),0,Math.PI*2);g.stroke()
    }
  },[masks,frame,src,tool,stroke,focused,cursor])
  return <canvas aria-label={'Markera '+layers[tool.layer]+'. Piltangenter flyttar markören. Enter börjar och avslutar ett drag.'} className="paint" ref={ref} tabIndex={0} onContextMenu={e=>e.preventDefault()} onFocus={()=>focus(true)} onBlur={()=>{focus(false);setStroke(null)}} onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId);start(point(e),e.button===2)}} onPointerMove={e=>{if(stroke||focused)move(point(e))}} onPointerCancel={()=>setStroke(null)} onPointerUp={end} onKeyDown={e=>{
    if(e.key==='Escape'){setStroke(null);e.currentTarget.blur();return}
    const step=e.shiftKey?.05:.01
    if(e.key.startsWith('Arrow')){
      e.stopPropagation();e.preventDefault()
      move([clamp(cursor[0]+(e.key==='ArrowRight'?step:e.key==='ArrowLeft'?-step:0),0,1),clamp(cursor[1]+(e.key==='ArrowDown'?step:e.key==='ArrowUp'?-step:0),0,1)])
    }
    if(e.key==='Enter'||e.key===' '){e.preventDefault();e.stopPropagation();if(stroke)end();else start(cursor)}
  }}/>
}
function Visual({asset,seconds,play,volume=0,speed=1}:{asset:Asset,seconds:number,play:boolean,volume?:number,speed?:number}){
  const el=useRef<HTMLVideoElement>(null)
  function sync(force=false){
    const v=el.current
    if(!v||v.readyState===0)return
    v.volume=clamp(volume,0,1);v.muted=!volume
    v.playbackRate=clamp(speed,.25,4)
    const t=clamp(seconds,0,Math.max(0,v.duration-.01))
    if(force||Math.abs(v.currentTime-t)>(play?.12:.009)) v.currentTime=t
    if(play&&v.paused&&seconds<v.duration&&seconds>=0)v.play().catch(()=>{})
    if((!play||seconds>=v.duration||seconds<0)&&!v.paused)v.pause()
  }
  useEffect(()=>sync(),[seconds,play,volume,speed,asset.url])
  return asset.kind==='image'?<img src={asset.url} alt={asset.name}/>:<video key={asset.url} aria-label={asset.name} ref={el} src={asset.url} onLoadedMetadata={()=>sync(true)} playsInline preload="auto"/>
}
function Mixer(){
  const {p,now,byId,playing}=useStudio()
  const speech=(p.audio||[]).some(a=>a.track==='voice'&&!a.mute&&a.start<=now&&now<a.start+a.duration)
  return <div hidden>{p.audio?.map((a,i)=>{
    const media=byId(a.assetId)
    if(!media||!playing||a.mute||a.start>now||now>=a.start+a.duration)return null
    const t=now-a.start,fade=a.fade?Math.min(1,t/a.fade,(a.duration-t)/a.fade):1
    return <Visual key={i} asset={media} play={playing} seconds={a.sourceIn+t} volume={a.volume*fade*(speech&&a.duck&&a.track==='music'?.25:1)}/>
  })}</div>
}
export function Player(){
  const {p,s,src,e,tab,time,now,index,frame,total,playing,setPlaying,compare,setCompare,queueJob,tool,byId,update,changeShot,notify,pick,upload,setSelected,setTime,seek,inspect,fail,left,setLeft,right,setRight,preview,jobs,offset,assets}=useStudio()
  const [split,setSplit]=useState(50)
  const [side,setSide]=useState(false)
  const [zoom,setZoom]=useState(1)
  const [center,setCenter]=useState('50% 50%')
  const container=useRef<HTMLDivElement>(null)
  const clockRef=useRef(now);clockRef.current=now
  const pRef=useRef(p);pRef.current=p
  useEffect(()=>{
    if(!playing)return
    let at=performance.now(),handle=0
    const first=clockRef.current>=total-1/p.fps?0:clockRef.current
    const tick=(t:number)=>{
      const next=first+Math.max(0,t-at)/1000
      if(next>=total){setPlaying(false);seek(total);return}
      const pos=findShot(pRef.current,next)
      setSelected(pos.index);setTime(pos.time)
      handle=requestAnimationFrame(tick)
    }
    handle=requestAnimationFrame(tick)
    return ()=>cancelAnimationFrame(handle)
  },[playing,total,p.fps])
  async function capture(){
    const visual=container.current?.querySelector<HTMLVideoElement|HTMLImageElement>('.source video,.source img')
    if(!visual||!src||!s)return
    try{
      setPlaying(false)
      const canvas=document.createElement('canvas')
      canvas.width=visual instanceof HTMLVideoElement?visual.videoWidth:visual.naturalWidth
      canvas.height=visual instanceof HTMLVideoElement?visual.videoHeight:visual.naturalHeight
      const g=canvas.getContext('2d')!;g.drawImage(visual,0,0)
      const blob=await new Promise<Blob|null>(resolve=>canvas.toBlob(resolve,'image/png'))
      if(!blob)throw Error('Kunde inte läsa aktuell bildruta.')
      const a=await upload(new File([blob],'Referens-'+(index+1)+'-'+frame+'.png',{type:'image/png'}))
      changeShot({referenceIds:[a.id,...s.referenceIds]})
      notify('Referensbild sparad i Media och vald för scenen.')
    }catch(error){fail(error)}
  }
  const editing=tab==='Masker'&&!compare
  const generated=jobs.find(j=>j.kind==='preview'&&j.result?.assetId&&j.params?.project?.shots?.[0]?.id===s?.id)
  const previous=byId(generated?.result?.assetId)
  const risk=jobs.find(j=>['sam','track'].includes(j.kind)&&j.status==='done'&&j.params?.shot?.id===s?.id)?.result?.riskFrames?.includes(frame)
  const splitJob=compare&&jobs.find(j=>j.result?.assetId===compare.id&&j.kind==='preview')
  const begin=splitJob?.params?.project?.shots?.[0]?.sourceIn
  const start=begin!==undefined&&s?Math.max(0,begin-s.sourceIn):0
  const cue=p.captions?.find(c=>c.start<=now&&now<c.end)
  const speed=(e.speed||1)+((e.endSpeed||e.speed||1)-(e.speed||1))*time/(s?.duration||1)
  const ratio=(src?.width||16)/(src?.height||9)
  const [w,setW]=useState(640),[h,setH]=useState(360)
  const holder=useRef<HTMLDivElement>(null)
  useLayoutEffect(()=>{
    const obs=new ResizeObserver(([a])=>{setW(a.contentRect.width);setH(a.contentRect.height)})
    if(holder.current)obs.observe(holder.current)
    return ()=>obs.disconnect()
  },[])
  const two=compare&&side
  const width=Math.max(0,Math.floor(Math.min(two?(w-8)/2:w,h*ratio)))
  const image={width,height:width/ratio,transform:zoom===1?'':('scale('+zoom+')'),transformOrigin:center}
  return <section className="player" aria-label="Spelare" ref={container}>
    <div className="row viewerBar">
      <B i="panel" tip={left?'Dölj bibliotek':'Visa bibliotek'} onClick={()=>setLeft(!left)}/>
      <span className="mono tiny">{src?.width?src.width+' × '+src.height:p.aspectRatio} · {p.fps} fps</span>
      <span className="grow"/>
      {src&&<>
        <B i="camera" tip="Spara aktuell bildruta som referens" disabled={s?.locked} onClick={capture}/>
        <B i="search" tip="Förstora kanter vid pekaren" aria-pressed={zoom>1} onClick={()=>setZoom(zoom===1?2:zoom===2?4:1)}>{zoom}×</B>
        <B i="compare" tip="Jämför med en rendering" aria-pressed={!!compare} onClick={()=>{if(compare)setCompare(undefined);else if(previous)setCompare(previous);else preview()}}>Jämför</B>
      </>}
      <B i="maximize" tip="Helskärm" onClick={()=>document.fullscreenElement?document.exitFullscreen():container.current?.requestFullscreen().catch(fail)}/>
      <B i="panelR" tip={right?'Dölj verktyg':'Visa verktyg'} onClick={()=>setRight(!right)}/>
    </div>
    <div className="viewport" ref={holder} onPointerMove={ev=>{
      if(zoom===1||ev.buttons)return
      const r=ev.currentTarget.getBoundingClientRect()
      setCenter(100*(ev.clientX-r.left)/r.width+'% '+100*(ev.clientY-r.top)/r.height+'%')
    }}>
      {src&&s?<><div className="screen source" style={image}>
        <Visual asset={src} seconds={sourceTime(s,time)} play={playing} volume={e.mute?0:e.volume??1} speed={speed}/>
        {!compare&&tab==='Lager'&&e.overlays?.map((layer,i)=>{
          const a=byId(layer.assetId)
          return a&&<div className="layerView" key={i} style={{left:layer.x*100+'%',top:layer.y*100+'%',width:layer.width*100+'%',height:layer.height*100+'%',opacity:layer.opacity}}>
            <Visual asset={a} seconds={time} play={playing}/>
          </div>
        })}
        {editing&&!s.locked&&<Paint key={s.id}/>}
        {!compare&&!editing&&cue&&<span className="cue" dir="auto">{cue.text}</span>}
        {compare&&!side&&<div className="after" style={{clipPath:'inset(0 0 0 '+split+'%)'}}><Visual asset={compare} seconds={time-start} play={playing}/></div>}
        {compare&&!side&&<div className="divider" style={{left:split+'%'}}/>}
      </div>
      {compare&&side&&<div className="screen" style={image}><Visual asset={compare} seconds={time-start} play={playing}/></div>}
      {!compare&&<Mixer/>}</>:<div className="empty">
        <I n={s?'ai':'film'} size={38}/>
        <h2>{s?.sourceAssetId?'Källfilen saknas':s?'Skapa scenens första bild':'Börja med ett klipp'}</h2>
        <p>{s?'Välj en fil från Media eller generera ett klipp.':'Dra in film, bild eller ljud här.'}</p>
        <div className="row"><B i="upload" className="primary" onClick={()=>pick()}>Importera media</B>{s&&<B i="ai" onClick={()=>inspect('Skapa')}>Skapa</B>}</div>
      </div>}
    </div>
    {compare&&<div className="row info"><small>Före</small><input type="range" disabled={side} aria-label="Före och efter" value={split} onChange={ev=>setSplit(+ev.target.value)}/><small>Efter</small><B i="compare" tip="Sida vid sida" aria-pressed={side} onClick={()=>setSide(!side)}/><B i="close" tip="Avsluta jämförelse" onClick={()=>setCompare(undefined)}/></div>}
    {editing&&src&&<div className="row info"><b style={{color:colors[tool.layer]}}>{layers[tool.layer]}</b><span>Ruta {frame}</span><small className={risk?'warning':''}>{risk?'Osäker spårning • kontrollera masken':s?.locked?'Lås upp scenen för att måla':!tool.show?'Dold mask':s?.masks?.some(m=>m.layer===tool.layer&&m.frame===frame)?'Nyckelruta':'Kontrollera kanter och händer'}</small></div>}
    <div className="row transport">
      <span className="mono">{clock(now,p.fps)} <small>/ {clock(total)}</small></span>
      <div className="row">
        <B tip="Föregående bildruta (←)" i="prev" disabled={!total} onClick={()=>seek(now-1/p.fps)}/>
        <B tip={playing?'Pausa':'Spela'} i={playing?'pause':'play'} className="primary play" disabled={!total} onClick={()=>setPlaying(!playing)}/>
        <B tip="Nästa bildruta (→)" i="next" disabled={!total} onClick={()=>seek(now+1/p.fps)}/>
      </div>
      <div className="row"><small className="sourceLabel">{compare?'Jämförelse':tab==='Lager'?'Lager':'Källbild'}</small><B i="film" tip="Rendera scen med alla ändringar" disabled={!src} onClick={()=>preview()}>Se scen</B></div>
    </div>
    <input className="scrubber" type="range" aria-label="Spolning" min={0} max={Math.max(0,total-1/p.fps)} value={now} step={1/p.fps} disabled={!total} onChange={e=>seek(+e.target.value)}/>
  </section>
}
