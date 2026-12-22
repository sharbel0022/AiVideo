import {useEffect,useLayoutEffect,useRef,useState,type ButtonHTMLAttributes,type ReactNode} from 'react'
import {type Asset,type Model} from './domain'
const icons={
  plus:'M12 4v16M4 12h16',minus:'M5 12h14',right:'M5 12h14m-6-6 6 6-6 6',back:'M19 12H5m6-6-6 6 6 6',down:'M12 4v16m6-6-6 6-6-6',up:'M12 20V4m6 6-6-6-6 6',close:'M5 5l14 14m0-14L5 19',
  play:'M6 4v16l13-8z',pause:'M8 5v14m8-14v14',prev:'M5 5v14M18 5 8 12l10 7z',next:'M19 5v14M6 5l10 7L6 19z',
  upload:'M4 14v5q0 1 1 1h14q1 0 1-1v-5M12 15V3m-5 5 5-5 5 5',download:'M3 16v4h18v-4M12 3v12m-5-5 5 5 5-5',folder:'M3 6q0-2 2-2h5l2 3h7q2 0 2 2v9q0 2-2 2H5q-2 0-2-2zM3 10h18',
  edit:'M3 21l1-5L17 3q1-1 2 0l2 2q1 1 0 2L8 20zM15 5l4 4',film:'M3 4h18v16H3zM7 4v16m10 0V4M7 12h10M3 8h4m-4 8h4m10-8h4m-4 8h4',
  camera:'M3 6h12v12H3zM15 10l6-3v10l-6-3',story:'M3 5q5-2 9 1 4-3 9-1v14q-5-2-9 1-4-3-9-1zM12 6v14M6 8h3m-3 4h3m6-4h3m-3 4h3',
  ai:'M9 4Q9 11 2 12q7 1 7 8 1-7 8-8-7-1-8-8zm9-3q0 4-4 4 4 0 4 4 0-4 4-4-4 0-4-4zM18 16v5m-2.5-2.5h5',
  chip:'M5 5h14v14H5zM9 9h6v6H9zM8 2v3m8-3v3M8 19v3m8-3v3M2 8h3m-3 8h3m14-8h3m-3 8h3',
  settings:'M3 7h3m4 0h11M3 17h11m4 0h3M6 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0m8 10a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
  queue:'M3 5h18M3 11h10M3 17h7m6-7v10l6-5z',check:'M4 12l5 5L20 6',undo:'M9 4 3 10l6 6M3 10h12q6 0 6 6v3',redo:'M15 4l6 6-6 6m6-6H9q-6 0-6 6v3',
  split:'M3 6a3 3 0 1 0 6 0 3 3 0 1 0-6 0m0 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0M8 8l13 12M8 16 21 4',
  copy:'M8 8h12v12H8zM15 5V3H3v12h2',trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
  image:'M3 4h18v16H3zM3 17l6-6 4 4 2-2 6 6M15 9h.1',sound:'M3 10h4l5-5v14l-5-5H3zM15 9q3 3 0 6m3-9q6 6 0 12',
  music:'M9 17V6l11-3v12M9 17a3 3 0 1 1-6 0 3 3 0 1 1 6 0m11-2a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  mic:'M9 5a3 3 0 1 1 6 0v7a3 3 0 1 1-6 0zM5 11a7 7 0 1 0 14 0M12 18v4m-3 0h6',text:'M4 8V5h16v3M12 5v14m-4 0h8',
  layers:'M3 8l9-5 9 5-9 5zM3 12l9 5 9-5M3 16l9 5 9-5',panel:'M3 4h18v16H3zM9 4v16',panelR:'M3 4h18v16H3zM15 4v16',
  lock:'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3M12 14v3',unlock:'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0',
  clock:'M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20M12 6v6l4 2',maximize:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
  compare:'M9 5H3v14h6m6 0h6V5h-6M12 2v20',file:'M5 3h9l5 5v13H5zM14 3v5h5M8 12h8m-8 4h5',home:'M3 11l9-8 9 8M5 9v12h14V9M10 21v-7h4v7',
  help:'M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20M9 9a3 3 0 1 1 4 3q-1 0-1 2m0 3v.2',
  use:'M3 5h14v14H3zM10 10v4m-2-2h4M21 7v10',search:'M10 3a7 7 0 1 0 0 14 7 7 0 1 0 0-14M15 15l6 6',
  dice:'M4 4h16v16H4zM8 8h.1m3.9 4h.1m3.9 4h.1',brush:'M9 13l9-10q4-1 3 3l-9 10zM9 14q-4 0-4 4l-2 3q9 0 8-5',dot:'M12 4a8 8 0 1 0 0 16 8 8 0 1 0 0-16M12 10v4m-2-2h4',
  box:'M3 5h18v14H3z',erase:'M3 13 14 2l8 8-11 11H9zM7 9l8 8M9 21h12',alert:'M12 3 2 20h20zM12 9v4m0 3v.5',
  fit:'M8 3v5H3m13-5v5h5M8 21v-5H3m13 5v-5h5'
}
export type Icon=keyof typeof icons
export function I({n,size=17}:{n:Icon,size?:number}){
  return <svg width={size} height={size} viewBox="0 0 24 24" fill={n==='play'?'currentColor':'none'} stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={icons[n]}/></svg>
}
export function B({i,tip,children,...rest}:ButtonHTMLAttributes<HTMLButtonElement>&{i?:Icon,tip?:string}){
  return <button type="button" className={children?'':'icon'} title={tip} aria-label={!children?tip:undefined} {...rest}>{i&&<I n={i}/>}{children}</button>
}
export function Modal({title,children,close,wide=false}:{title:string,children:ReactNode,close:()=>void,wide?:boolean}){
  const el=useRef<HTMLDialogElement>(null)
  useLayoutEffect(()=>{
    const d=el.current!,previous=document.activeElement
    d.showModal()
    return ()=>{
      d.close()
      if(previous instanceof HTMLElement&&previous.isConnected)previous.focus({preventScroll:true})
    }
  },[])
  return <dialog ref={el} aria-label={title} className={wide?'wide':''} onCancel={e=>{e.preventDefault();close()}}><div className="dialogHead row"><h2 className="grow">{title}</h2><B tip="Stäng" i="close" onClick={close}/></div><div className="dialogBody stack">{children}</div></dialog>
}
export function Field({label,value,onChange,rows=0,hint,max=2000}:{label:string,value:string,onChange:(v:string)=>void,rows?:number,hint?:string,max?:number}){
  const props={value:value??'',maxLength:max,placeholder:hint,dir:'auto',onChange:(e:React.ChangeEvent<HTMLInputElement|HTMLTextAreaElement>)=>onChange(e.target.value)}
  return <label className="field">{label}{rows?<textarea rows={rows} {...props}/>:<input type="text" {...props}/>}</label>
}
export function Num({label,value,onChange,min=0,max=7200,step=.01}:{label:string,value:number,onChange:(v:number)=>void,min?:number,max?:number,step?:number}){
  const [v,set]=useState(String(value))
  useEffect(()=>set(String(value)),[value])
  return <label className="field">{label}<input type="number" value={v} step={step} min={min} max={max} onChange={e=>{
    set(e.target.value)
    const n=e.target.valueAsNumber
    if(isFinite(n)&&n>=min&&n<=max&&(step!==1||Number.isInteger(n)))onChange(n)
  }} onBlur={()=>set(String(value))}/></label>
}
export function Range({label,value,onChange,min=0,max=1,step=.01}:{label:string,value:number,onChange:(v:number)=>void,min?:number,max?:number,step?:number}){
  return <label className="field"><span className="row">{label}<output>{value}</output></span><input type="range" aria-label={label} min={min} max={max} step={step} value={value} onChange={e=>onChange(e.target.valueAsNumber)}/></label>
}
export function Check({label,value,onChange}:{label:string,value?:boolean,onChange:(v:boolean)=>void}){
  return <label className="row checkbox"><input type="checkbox" checked={!!value} onChange={e=>onChange(e.target.checked)}/>{label}</label>
}
export function Select<T extends string>({label,value,onChange,options}:{label:string,value:T,onChange:(v:T)=>void,options:string[]|Record<string,string>}){
  const list=Array.isArray(options)?Object.fromEntries(options.map(v=>[v,v])):options
  return <label className="field">{label}<select value={value} onChange={e=>onChange(e.target.value as T)}>{!(value in list)&&<option value={value}>{value||'Välj…'}</option>}{Object.entries(list).map(([v,n])=><option key={v} value={v}>{n}</option>)}</select></label>
}
export function Thumb({a}:{a?:Asset}){
  return a?.thumb?<img alt="" className="thumb" loading="lazy" src={a.thumb}/>:<span className="thumb"><I n={a?.kind==='audio'?'music':'image'} size={22}/></span>
}
export function ModelButton({model,children,why,...props}:{model?:Model,why?:string,children:ReactNode}&ButtonHTMLAttributes<HTMLButtonElement>){
  const reason=!model?.ready?model?.message||'Modellen är inte redo. Se Modeller.':why
  return <div className="modelButton"><B i="ai" disabled={!!reason} title={reason||model?.name} {...props}>{children}</B>{reason&&<small>{reason}</small>}</div>
}
