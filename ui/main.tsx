import {useEffect,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {blank,clock,missingRefs,jobName,lengthOf} from './domain'
import {Studio,useStudio,useStudioRoot} from './store'
import {B,I,Thumb} from './widgets'
import {Dialogs,Report} from './Dialogs'
import {Editor} from './Editor'
import {Story} from './Story'
import {Director} from './Director'
import './styles.css'
import './studio.css'

function Home(){
  const {state,open,byId,show,modal,pick}=useStudio()
  const demo=state.projects.find(p=>p.projectId==='nyckeln-till-slottet')
  const film=byId('demoMovie'),poster=byId('demoCastle'),compare=byId('demoCompare')
  const [q,setQ]=useState('')
  const recent=state.projects.filter(p=>p.title.toLowerCase().includes(q.toLowerCase()))
  return <main className="home scroll"><div className="homeContent">
    {demo&&<section className="hero">
      {poster&&<img src={poster.url} alt="Ett vinterslott i månsken"/>}
      <div className="heroInfo">
        <span className="eyebrow"><I n="film" size={16}/> Demoprojekt</span>
        <h1>Nyckeln till slottet</h1>
        <p>En nyckel. Ett förvandlat rum. En annan vinter.</p>
        <div className="row heroActions">
          {film&&<B i="play" className="primary" onClick={()=>show(film)}>Spela film · {clock(film.duration)}</B>}
          <B i="edit" onClick={()=>open(demo)}>Öppna i studion</B>
          {compare&&<B i="compare" tip="Se jämförelse" onClick={()=>show(compare)}/>}
          {byId('demoVaceCompare')&&<B i="brush" tip="Se jämförelse av generativt plaggbyte" onClick={()=>show(byId('demoVaceCompare')!)}>Plaggprov</B>}
        </div>
      </div>
    </section>}
    {state.demoError&&<p className="warning">{state.demoError}</p>}
    <div className="homeTitle row"><h2 className="grow">Börja skapa</h2><B i="file" className="link" onClick={()=>pick('json')}>Importera Astra-JSON</B></div>
    <div className="choices">
      <button onClick={()=>open(blank('Min regiplan'),'director',true)}><span><I n="ai" size={24}/></span><div><strong>AI-regi</strong><small>Planera med Astra eller lokalt</small></div><I n="right"/></button>
      <button onClick={()=>modal('new')}><span><I n="plus" size={24}/></span><div><strong>Nytt projekt</strong><small>Välj format och bildfrekvens</small></div><I n="right"/></button>
      <button onClick={()=>pick('new')}><span><I n="film" size={24}/></span><div><strong>Redigera min video</strong><small>Öppna ett eget klipp</small></div><I n="right"/></button>
      <button onClick={()=>open(blank('Min berättelse'),'story',true)}><span><I n="story" size={24}/></span><div><strong>Skapa från berättelse</strong><small>Gör en idé till scener</small></div><I n="right"/></button>
    </div>
    <div className="homeTitle row"><h2 className="grow">Senaste projekt</h2>
      <input type="search" placeholder="Sök projekt…" aria-label="Sök projekt" value={q} onChange={e=>setQ(e.target.value)}/>
    </div>
    {!recent.length&&<p>{q?'Inga matchande projekt.':'Dra in din första film eller skapa ett tomt projekt.'}</p>}
    <section className="projects">
      {recent.map(doc=><button key={doc.projectId} onClick={()=>open(doc)} className="project">
        <Thumb a={doc===demo?byId('demoReference'):byId(doc.shots[0]?.sourceAssetId)}/>
        <div className="grow"><strong dir="auto">{doc.title}</strong><small>{clock(lengthOf(doc.shots))} · {doc.shots.length} {doc.shots.length===1?'scen':'scener'} · {doc.aspectRatio}</small></div>
      </button>)}
    </section>
  </div></main>
}
function Header(){
  const {state,opened,p,mode,setMode,home,status,modal,queue,offline,save}=useStudio()
  const missing=opened?missingRefs(p,state.assets).length:0
  const running=queue.find(j=>j.status==='running')
  return <header className={'row '+(opened?'workspace':'')}>
    <B className="brand" aria-label="Till startsidan" tip="Till startsidan" onClick={home}><img src="/mark.svg" alt=""/><span>{state.settings?.name||'Filmverkstan'}</span></B>
    {opened?<><span className="separator"/>
      <button className="projectTitle" title="Projektinställningar och historik" onClick={()=>modal('save')}><span dir="auto">{p.title}</span><I n="edit" size={14}/></button>
      {missing?<button className="warning" onClick={()=>modal('save')}><I n="alert"/>Saknas ({missing})</button>:<button className={'saveInfo '+(status==='Spara igen'?'warning':'')} onClick={save} title="Spara (Ctrl+S)">{status}</button>}
      <nav className="row" aria-label="Arbetsyta"><B i="ai" aria-pressed={mode==='director'} onClick={()=>setMode('director')}>AI-regi</B><B i="story" aria-pressed={mode==='story'} onClick={()=>setMode('story')}>Manus</B><B i="film" aria-pressed={mode==='edit'} onClick={()=>setMode('edit')}>Redigera</B><B i="compare" aria-pressed={mode==='quality'} onClick={()=>setMode('quality')}>Kvalitet</B></nav>
    </>:<span className="local"><i className={offline?'off':''}/>{offline?'Ingen kontakt':'Lokal studio'}</span>}
    <span className="grow"/>
    {!opened&&<Report/>}
    <B i="chip" className="modelLink" aria-label="Modeller" title="Modeller" onClick={()=>modal('models')}><span>Modeller</span></B>
    <B className="queueLink" i="queue" title={running?jobName[running.kind]+' · '+running.message:'Jobbkö'} onClick={()=>modal('jobs')}>Jobbkö{queue.length?' '+queue.length:''}{running?<span className="accent">{Math.round(100*running.progress)}%</span>:null}</B>
    <B i="settings" tip="Studioinställningar" onClick={()=>modal('settings')}/>
    {opened&&<><B i="help" tip="Kortkommandon" onClick={()=>modal('help')}/><B className="primary" i="download" onClick={()=>modal('export')}>Exportera</B></>}
  </header>
}
function App(){
  const studio=useStudioRoot()
  const {state,file,opened,p,mode,dialog,files,notice,busy,problem,setProblem,offline,playing,setPlaying,undo,seek,now,save,total}=studio
  const [hover,setHover]=useState(false)
  useEffect(()=>{
    function keyboard(e:KeyboardEvent){
      if(!opened||dialog||e.defaultPrevented)return
      const tag=(e.target as Element)?.tagName
      if(['INPUT','SELECT','TEXTAREA'].includes(tag))return
      if((e.metaKey||e.ctrlKey)&&['s','z','y'].includes(e.key.toLowerCase())){
        e.preventDefault()
        if(e.key.toLowerCase()==='s')save()
        else undo(e.shiftKey||e.key.toLowerCase()==='y')
      }
      if(mode!=='edit'||!total)return
      if(e.key===' '&&tag!=='BUTTON'){e.preventDefault();setPlaying(!playing)}
      if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();seek(now+(e.key==='ArrowRight'?1:-1)/p.fps)}
    }
    document.addEventListener('keydown',keyboard)
    return ()=>document.removeEventListener('keydown',keyboard)
  })
  return <Studio.Provider value={studio}>
    <div className="shell" onDragOver={e=>{e.preventDefault();if(e.dataTransfer.types.includes('Files'))setHover(true)}} onDragLeave={e=>{if(!e.relatedTarget)setHover(false)}} onDrop={e=>{e.preventDefault();setHover(false);if(e.dataTransfer.files.length)files(Array.from(e.dataTransfer.files),opened?'import':'new')}}>
      <input hidden ref={file} type="file" onChange={e=>files(Array.from(e.currentTarget.files||[]))}/>
      <Header/>
      {!state.token?<div className="empty"><h2>{offline?'Söker efter den lokala servern…':'Öppnar studion…'}</h2></div>:!opened?<Home/>:mode==='edit'?<Editor/>:mode==='story'?<Story/>:<Director key={p.projectId}/>}
      {hover&&<div className="drop"><I n="upload" size={38}/>Släpp här för att importera</div>}
      {!dialog&&(problem||offline||busy||notice)&&<div className={'toast row '+(problem||offline?'warning':'')} role={problem?'alert':'status'}>{offline?'Tappade anslutningen. Försöker igen…':problem||busy||notice}{!!problem&&<B i="close" tip="Stäng meddelande" onClick={()=>setProblem('')}/>}</div>}
      <Dialogs/>
    </div>
  </Studio.Provider>
}
createRoot(document.getElementById('root')!).render(<App/>)
