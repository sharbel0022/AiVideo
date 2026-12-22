import {useState,useRef,useEffect,type DragEvent} from 'react'
import {clamp,clock,lengthOf,newShot,round,titleOf,uid,type Asset} from './domain'
import {useStudio} from './store'
import {B,Check,Field,I,Thumb} from './widgets'
import {Player} from './Player'
import {Inspector} from './Inspector'
export function Cards(){
  const {p,byId,move,select,index,insert,changeShot,mode}=useStudio()
  return <div className={'cards '+mode}>
    {p.shots.map((item,i)=>{
      const a=byId(item.sourceAssetId)||byId(item.referenceIds[0])
      return <article key={item.id} className={'shotCard '+(index===i?'current':'')} draggable onDragStart={e=>e.dataTransfer.setData('shot',String(i))} onDragOver={e=>e.preventDefault()} onDrop={e=>{const src=e.dataTransfer.getData('shot');if(src!=='')move(+src,i)}}>
        <button className="cardSelect" aria-pressed={i===index} onClick={()=>select(i)}>
          <div className="poster"><Thumb a={a}/><span className="stamp">{uid(i)}</span><span className="timecode">{round(item.duration)} s</span></div>
          <div className="cardText"><strong dir="auto">{titleOf(item,i)}</strong><small className={a?'':'warning'}>{a?.name||'Källa saknas'}</small></div>
        </button>
        <div className="row cardButtons">
          <B i={item.locked?'lock':'unlock'} tip={item.locked?'Lås upp scen':'Lås scen'} aria-pressed={!!item.locked} onClick={()=>changeShot({locked:!item.locked},i)}/>
          <span className="grow"/>
          <B i={mode==='story'?'back':'up'} tip="Flytta scen tidigare" disabled={!i} onClick={()=>move(i,i-1)}/>
          <B i={mode==='story'?'right':'down'} tip="Flytta scen senare" disabled={i===p.shots.length-1} onClick={()=>move(i,i+1)}/>
        </div>
      </article>
    })}
    <B i="plus" className="dashed" onClick={()=>insert()}>Lägg till scen</B>
  </div>
}
function Library(){
  const {lib,setLib,assets,pick,addAsset,show,p,state,open}=useStudio()
  const [q,setQ]=useState('')
  const list=assets.filter(a=>a.name.toLowerCase().includes(q.toLowerCase()))
  return <aside className="library" aria-label="Bibliotek">
    <div className="row tabs"><B aria-pressed={lib==='Scener'} onClick={()=>setLib('Scener')}>Scener {p.shots.length}</B><B aria-pressed={lib==='Media'} onClick={()=>setLib('Media')}>Media</B><B aria-pressed={lib==='Projekt'} onClick={()=>setLib('Projekt')}>Projekt</B></div>
    <div className="scroll stack">
      <B i="upload" onClick={()=>pick()}>Importera media</B>
      {lib==='Scener'?<Cards/>:lib==='Projekt'?state.projects.map(doc=><button className="version" key={doc.projectId} aria-pressed={doc.projectId===p.projectId} onClick={()=>open(doc)}>{doc.title}</button>):<>
        <input aria-label="Sök media" placeholder="Sök media…" value={q} onChange={e=>setQ(e.target.value)}/>
        {!list.length&&<p>{q?'Inga träffar.':'Dra hit en fil eller välj Importera media.'}</p>}
        <div className="libraryGrid">
          {list.map(a=><div key={a.id} className="asset" draggable onDragStart={e=>e.dataTransfer.setData('asset',a.id)}>
            <button className="stack assetBtn" onClick={()=>show(a)} title={a.name}><Thumb a={a}/><span>{a.name}</span></button>
            <B i="plus" tip={'Lägg till '+a.name} onClick={()=>addAsset(a)}/>
          </div>)}
        </div>
      </>}
    </div>
  </aside>
}
function Timeline(){
  const {s,p,index,byId,total,now,seek,select,move,inspect,update,setLayerIndex,setAudioIndex,setCaptionIndex,snap,setSnap,addAsset,split,duplicate,remove,frame,undo,canUndo,canRedo,insert}=useStudio()
  const [zoom,setZoom]=useState(1)
  const ref=useRef<HTMLDivElement>(null)
  let end=0
  const spans=p.shots.map(q=>{const start=end;end+=q.duration;return start})
  const lanes={music:[] as number[],voice:[] as number[]}
  const tops=(p.audio||[]).map(q=>{
    const row=lanes[q.track]
    const open=row.findIndex(end=>end<=q.start)
    const n=open<0?row.length:open
    row[n]=q.start+q.duration
    return n
  })
  const laneCount=(type:'music'|'voice')=>Math.max(1,lanes[type].length)
  const highest=p.shots.reduce((n,shot)=>Math.max(n,shot.edit?.overlays?.length||0),0)
  const overlays=Array.from({length:highest},(_,i)=>highest-i-1)
  const rows={minHeight:142+highest*27,gridTemplateRows:'24px '+'24px '.repeat(highest)+'minmax(32px,1.55fr) '+(['music','voice'] as const).map(key=>'minmax('+Math.min(laneCount(key)*24,48)+'px,1fr)').join(' ')+' minmax(24px,1fr)'}

  const pct=(n:number)=>100*n/(total||1)+'%'
  const ticks=[1,2,5,10,15,30,60,120,240,600,1200,2400].find(n=>total/n<12*zoom)||2400
  useEffect(()=>{
    const a=ref.current
    if(!a||!total)return
    const px=a.scrollWidth*now/total
    if(px<a.scrollLeft||px>a.scrollLeft+a.clientWidth-4)a.scrollLeft=Math.max(0,px-a.clientWidth/3)
  },[now,total,zoom])
  function position(e:React.MouseEvent){
    const r=e.currentTarget.getBoundingClientRect()
    const sec=(e.clientX-r.left)/r.width*total
    const next=snap?spans.find(k=>Math.abs(k-sec)*r.width/(total||1)<9):undefined
    return next??round(Math.round(sec*p.fps)/p.fps)
  }
  function drop(e:DragEvent,idx:number){
    const a=byId(e.dataTransfer.getData('asset')),shot=e.dataTransfer.getData('shot'),audio=e.dataTransfer.getData('audio'),cap=e.dataTransfer.getData('caption')
    if(a){if(a.kind==='audio')addAsset(a);else insert(newShot(a),idx);return}
    if(shot!=='')move(+shot,Math.min(p.shots.length-1,idx))
    const start=position(e)
    if(audio!=='')update({audio:p.audio?.map((q,i)=>i===+audio?{...q,start}:q)})
    if(cap!=='')update({captions:p.captions?.map((q,i)=>i===+cap?{...q,start,end:round(start+q.end-q.start)}:q)})
  }
  return <section className="timeline" aria-label="Tidslinje">
    <div className="row timelineBar">
      <h3>Tidslinje</h3>
      <B i="undo" tip="Ångra (Ctrl+Z)" disabled={!canUndo} onClick={()=>undo()}/><B i="redo" tip="Gör om (Ctrl+Y)" disabled={!canRedo} onClick={()=>undo(true)}/>
      <span className="separator"/>
      <B i="split" disabled={!frame||s?.locked} onClick={()=>split()}>Dela</B><B i="copy" disabled={!s} onClick={duplicate}>Duplicera</B>
      <B i="trash" tip="Ta bort klipp" disabled={!s||s.locked} onClick={remove}/>
      <span className="grow"/>
      <Check label="Fäst mot klipp" value={snap} onChange={setSnap}/>
      <B i="minus" tip="Minska zoom" disabled={zoom<=1} onClick={()=>setZoom(Math.max(1,zoom/2))}/>
      <input type="range" min={1} max={20} aria-label="Tidslinjens zoom" value={zoom} onChange={e=>setZoom(+e.target.value)}/>
      <B i="plus" tip="Öka zoom" disabled={zoom>=20} onClick={()=>setZoom(Math.min(20,zoom*2))}/>
      <B i="fit" tip="Visa hela filmen" onClick={()=>setZoom(1)}/>
    </div>
    <div className="tracks" style={{overflowY:'auto'}}>
      <div className="trackNames lanes" style={rows}><span>{clock(total)}</span>{overlays.map(n=><span key={n}><I n="layers"/>V{n+2}</span>)}<span><I n="film"/>Bild</span><span><I n="music"/>Ljud</span><span><I n="mic"/>Berättare</span><span><I n="text"/>Text</span></div>
      <div className="trackScroll" ref={ref}>
        <div className="lanes bars" style={{...rows,width:zoom*100+'%'}} onDragOver={e=>e.preventDefault()} onDrop={e=>{const t=position(e);const pos=spans.findIndex(k=>k>=t);drop(e,pos===-1?p.shots.length:pos)}}>
          <div className="ruler" onClick={e=>seek(position(e))}>{Array.from({length:Math.max(1,Math.ceil(total/ticks))},(_,i)=><span key={i} style={{left:pct(i*ticks)}}>{clock(i*ticks)}</span>)}</div>
          {overlays.map(n=><div key={n} className="overlayTrack">{p.shots.map((item,i)=>{
            const layer=item.edit?.overlays?.[n]
            return layer&&<button key={item.id} style={{left:pct(spans[i]),width:pct(item.duration)}} onClick={()=>{select(i);setLayerIndex(n);inspect('Lager')}}>V{n+2} · {byId(layer.assetId)?.name||'Saknas'}</button>
          })}</div>)}
          <div className="videoTrack">{p.shots.map((item,i)=>{
            const a=byId(item.sourceAssetId)
            return <button key={item.id} title={titleOf(item,i)} aria-pressed={index===i} style={{left:pct(spans[i]),width:pct(item.duration)}} draggable onDragStart={e=>e.dataTransfer.setData('shot',String(i))} onDrop={e=>{const source=e.dataTransfer.getData('shot');if(source!==''){e.stopPropagation();move(+source,i)}}} onClick={e=>{const r=e.currentTarget.getBoundingClientRect();const seconds=round(Math.round(clamp((e.clientX-r.left)/r.width,0,1)*item.duration*p.fps)/p.fps);select(i,clamp(seconds,0,item.duration-1/p.fps))}}>
              <Thumb a={a}/><span>{uid(i)} · {titleOf(item,i)}</span>
            </button>
          })}</div>
          {(['music','voice'] as const).map(track=><div key={track} className={track} style={{overflowY:laneCount(track)>2?'auto':'hidden'}}>
            {p.audio?.map((item,i)=>item.track===track&&<button key={i} draggable onDragStart={e=>e.dataTransfer.setData('audio',String(i))} title={byId(item.assetId)?.name} style={{left:pct(item.start),width:pct(item.duration),opacity:item.mute?.5:1,top:tops[i]*100/Math.min(laneCount(track),2)+'%',height:100/Math.min(laneCount(track),2)+'%'}} onClick={()=>{setAudioIndex(i);inspect('Ljud')}}>{byId(item.assetId)?.name||'Saknat ljud'}</button>)}
          </div>)}
          <div className="subtrack">{p.captions?.map((item,i)=><button key={i} draggable dir="auto" onDragStart={e=>e.dataTransfer.setData('caption',String(i))} style={{left:pct(item.start),width:pct(item.end-item.start)}} onClick={()=>{setCaptionIndex(i);inspect('Text');seek(item.start)}}>{item.text}</button>)}</div>
          <div className="playhead" style={{left:pct(now)}}/>
        </div>
      </div>
    </div>
  </section>
}
function Handle({value,resize,side}:{value:number,resize:(n:number)=>void,side:'vänster'|'höger'|'nedre'}){
  const first=useRef(0),horizontal=side==='nedre'
  return <div role="separator" aria-label={'Ändra '+side+' panel'} tabIndex={0} aria-valuenow={value} aria-orientation={horizontal?'horizontal':'vertical'} className={'handle '+(horizontal?'horizontal':'')} onKeyDown={e=>{if(e.key.startsWith('Arrow')){e.stopPropagation();e.preventDefault();resize(value+(['ArrowRight','ArrowUp'].includes(e.key)?12:-12))}}}
    onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId);first.current=value-(horizontal?-e.clientY:side==='vänster'?e.clientX:-e.clientX)}}
    onPointerMove={e=>{if(e.currentTarget.hasPointerCapture(e.pointerId))resize(first.current+(horizontal?-e.clientY:side==='vänster'?e.clientX:-e.clientX))}}/>
}
export function Editor(){
  const {left,right,p}=useStudio()
  const layerCount=p.shots.reduce((n,shot)=>Math.max(n,shot.edit?.overlays?.length||0),0)
  const [l,setL]=useState(250),[r,setR]=useState(310),[b,setB]=useState<number>()
  const timeline=b??Math.max(Math.round(clamp(innerHeight*.28,211,310)),210+layerCount*27)
  return <main className="editor" style={{gridTemplateRows:'minmax(0,1fr) 5px min('+timeline+'px, 42vh)'}}>
    <div className="bench" style={{gridTemplateColumns:(left?l+'px 5px ':'')+'minmax(0,1fr)'+(right?' 5px '+r+'px':'')}}>
      {left&&<><Library/><Handle side="vänster" value={l} resize={v=>setL(clamp(v,214,Math.min(innerWidth*.27,520)))}/></>}
      <Player/>
      {right&&<><Handle side="höger" value={r} resize={v=>setR(clamp(v,284,Math.min(innerWidth*.31,550)))}/><Inspector/></>}
    </div>
    <Handle side="nedre" value={timeline} resize={v=>setB(clamp(v,190,innerHeight*.42))}/>
    <Timeline/>
  </main>
}
