import {useState} from 'react'
import {cameras,clock,referencesInEdit,newShot,promptFor,recipes,round,saveFile,uid} from './domain'
import {B,Field,ModelButton,Num,Select,Thumb} from './widgets'
import {useStudio} from './store'
import {Cards} from './Editor'
import {names} from './Inspector'
export function Story(){
  const {p,s,index,update,changeShot,total,inspect,queueJob,pick,model,assets,byId,show,modal,duplicate,remove,fail,pending}=useStudio()
  const [duration,setDuration]=useState(round(total||12))
  const text=p.summary||''
  const images=assets.filter(a=>a.kind==='image')
  const create=(shot=false)=>queueJob('story',{language:p.language,text:text||s?.action,duration,project:p,shotId:shot?s?.id:undefined})
  function toShots(){
    const lines=text.split(/\n+/).map(v=>v.trim()).filter(Boolean)
    const locked=p.shots.filter(q=>q.locked)
    const open=duration-locked.reduce((a,b)=>a+b.duration,0)
    if(!lines.length||open<=0){fail('Ange text och en tid utöver de låsta scenerna.');return}
    const shots=lines.map(action=>({...newShot(),duration:open/lines.length,action}))
    p.shots.forEach((v,i)=>{if(v.locked)shots.splice(i,0,v)})
    update({shots})
  }
  async function make(kind:string){
    const choices=p.shots.filter(q=>!q.locked&&(q.action.trim()||q.prompt.trim()))
    if(!choices.length){fail('Skriv en handling i minst en olåst scen.');return}
    if(!confirm('Köa '+choices.length+' lokala jobb för olåsta scener? Du granskar resultatet för varje scen i jobbkön.'))return
    for(const q of choices){
      const assetId=q.referenceIds.find(v=>!referencesInEdit(q.edit).includes(v)&&byId(v)?.kind==='image')||(byId(q.sourceAssetId)?.kind==='image'?q.sourceAssetId:undefined)
      if(!await queueJob(kind==='image'?'image':assetId?'i2v':'t2v',{prompt:promptFor(p,q,recipes[p.style]),seed:q.seed,assetId},q.id,true))break
    }
    modal('jobs')
  }
  return <main className="storyboard">
    <aside className="scroll stack scriptPanel">
      <h2>Berättelse</h2>
      <Field label="Idé, manus eller scenlista" value={text} rows={7} max={16000} hint="En person hittar en nyckel. Den öppnar dörren till en annan vinter…" onChange={summary=>update({summary},'summary')}/>
      <div className="pair"><Select label="Språk" value={p.language} options={{sv:'Svenska',en:'Engelska',ar:'العربية'}} onChange={language=>update({language})}/><Num label="Önskad tid (s)" value={duration} min={1} onChange={setDuration}/></div>
      <small>Lokalt manus med {model('D')?.name||'Qwen'}. Välj AI-regi för Astra.</small>
      <ModelButton model={model('D')} why={!text.trim()?'Skriv en idé för att skapa ett lokalt manus.':''} className="primary" onClick={()=>create()}>Skapa manus</ModelButton>
      <B i="layers" disabled={!text.trim()} onClick={toShots}>En scen per rad</B>
      <small>Låsta scener behålls. AI-förslag granskas i jobbkön innan något byts ut.</small>
      <Field label="Roller, en per rad" rows={2} value={p.characters.join('\n')} onChange={v=>update({characters:v.split('\n')},'characters')}/>
      <Field label="Platser, en per rad" rows={2} value={p.locations.join('\n')} onChange={v=>update({locations:v.split('\n')},'locations')}/>
      <Select label="Stilrecept" options={['Eget',...Object.keys(recipes)]} value={Object.hasOwn(recipes,p.style)?p.style:'Eget'} onChange={style=>update({style:style==='Eget'?'':style})}/>
      <Field label="Stilinstruktion" rows={3} value={Object.hasOwn(recipes,p.style)?recipes[p.style]:p.style} onChange={style=>update({style},'style')}/>
      <div className="pair"><B i="upload" onClick={()=>pick('json')}>Läs JSON</B><B i="download" onClick={()=>saveFile(p.title+'.json',JSON.stringify(p,null,2))}>Spara JSON</B></div>
    </aside>
    <section className="scroll boardMain">
      <div className="row"><h2 className="grow">Storyboard</h2><small>{p.shots.length} scener · {clock(total,p.fps)}</small></div>
      <p>Byt ordning genom att dra korten eller använda pilarna.</p>
      <Cards/>
      {p.shots.length>0&&<div className="row wrap batch">
        <B i="image" disabled={pending>0||!model('C')?.ready} onClick={()=>make('image')}>Skapa scenbilder</B>
        <B i="film" disabled={pending>0||!model('F')?.ready} onClick={()=>make('video')}>Skapa alla klipp</B>
        <B i="right" className="primary" onClick={()=>inspect('Klipp')}>Till redigeringen</B>
      </div>}
      {p.shots.length>0&&<p>Scener med bildreferens använder den. Övriga skapas från text.</p>}
    </section>
    <aside className="scroll stack scriptPanel">
      {!s?<p>När du har skapat en scen kan du redigera den här.</p>:<>
        <div className="row"><h2 className="grow">Scen {uid(index)}</h2><B tip="Duplicera scen" i="copy" onClick={duplicate}/><B tip="Radera scen" i="trash" disabled={s.locked} onClick={remove}/><B i={s.locked?'lock':'unlock'} tip={s.locked?'Lås upp':'Lås'} onClick={()=>changeShot({locked:!s.locked})}/></div>
        <fieldset disabled={s.locked} className="stack">
          <Field label="Handling" value={s.action} rows={3} onChange={action=>changeShot({action})}/>
          <Num label="Längd (s)" value={s.duration} min={.01} onChange={duration=>changeShot({duration})}/>
          <ModelButton model={model('D')} why={!text&&!s.action?'Skriv en handling först.':''} onClick={()=>create(true)}>Skriv om denna scen</ModelButton>
          <Field label="Dialog" value={s.dialogue} rows={2} onChange={dialogue=>changeShot({dialogue})}/>
          <Field label="Berättarröst" value={s.narration} rows={2} onChange={narration=>changeShot({narration})}/>
          <Field label="Kläder" value={s.wardrobe} onChange={wardrobe=>changeShot({wardrobe})}/>
          <Field label="Miljö" value={s.background} onChange={background=>changeShot({background})}/>
          <Field label="Ljus" value={s.lighting} onChange={lighting=>changeShot({lighting})}/>
          <Select label="Kameraönskemål för AI" value={s.camera} options={['',...Object.keys(cameras)]} onChange={camera=>changeShot({camera})}/>
          <Field label="Kamerainstruktion" value={s.camera} onChange={camera=>changeShot({camera})}/>
          <Field label="Modellprompt" value={s.prompt} rows={3} onChange={prompt=>changeShot({prompt})}/>
          <Select label="Delad karaktärs-, plagg- eller miljöbild" value="" options={names(images.filter(a=>!s.referenceIds.includes(a.id)),'Lägg till referens')} onChange={v=>{if(v)changeShot({referenceIds:[v,...s.referenceIds]})}}/>
          <small>Första bilden blir aktiv referens. Välj en annan under Skapa.</small>
          {s.referenceIds.map((k,i)=><div className="row referenceRow" key={k+i}><button className="grow" disabled={!byId(k)} onClick={()=>show(byId(k)!)}><Thumb a={byId(k)}/>{byId(k)?.name||'Saknas'}</button><B tip={referencesInEdit(s.edit).includes(k)?'Ta först bort lagret eller plaggreferensen':'Koppla loss referens'} disabled={referencesInEdit(s.edit).includes(k)} i="close" onClick={()=>changeShot({referenceIds:s.referenceIds.filter(v=>v!==k)})}/></div>)}
          <B i="ai" className="primary" onClick={()=>inspect('Skapa')}>Skapa bild eller film</B>
        </fieldset>
      </>}
    </aside>
  </main>
}
