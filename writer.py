from packages import *
import subprocess,uuid,tempfile,copy
import jsonschema
def screenplay(params,progress=print):
    from server_validation import project_data
    lang=params['language']
    language={'sv':'svenska','ar':'arabiska','en':'engelska'}[lang]
    chosen=params.get('shotId')
    duration=params['duration']
    project=copy.deepcopy(params.get('project',{}))
    old=project.get('shots',[])
    count=1 if chosen else min(7,max(1,round(duration/4)))
    if chosen:
        target=next(s for s in old if s['id']==chosen)
        if target.get('locked'):raise ValueError('Tagningen är låst')
    fields=['action','background','wardrobe','lighting','camera','dialogue','narration','prompt']
    def obj(attrs):
        return dict(type='object',properties=attrs,required=list(attrs),additionalProperties=False)
    schema=obj({**{k:{'type':'string'} for k in ['title','summary','character','location']},'shots':{'type':'array','minItems':count,'maxItems':count,'items':obj({key:{'type':'string'} for key in fields})}})
    idea=params['text'][:2500]
    if chosen:idea+='\nByt denna scen och behåll sammanhanget: '+target['action'][:200]+'\n'+project.get('summary','')[:200]
    prompt=f"""<|im_start|>system
Du skriver filmscener. Svara som JSON. Skriv alla fält på {language}, men fältet prompt på engelska. Ange titel, kort sammanfattning, en rollfigur, plats och exakt {count} unika tagningar, var och en med handling, miljö, kläder, ljus, kamera, dialog, berättarröst och engelsk bildprompt. Högst 10 ord per fält. Följ händelserna i ordning. /no_think<|im_end|>
<|im_start|>user
{idea}<|im_end|>
<|im_start|>assistant
<think>

</think>

"""
    exe=H/'tools/llama/llama-completion.exe'
    if not exe.exists():exe=L/'tools/speech/llama/llama-completion.exe'
    model=H/'models/qwen/Qwen3-4B-Q4_K_M.gguf'
    progress(.08,'Qwen3 skriver manus på CPU')
    with tempfile.TemporaryDirectory(dir=H/'cache') as temp:
        f=Path(temp)/'prompt.txt'
        f.write_text(prompt,encoding='utf8')
        rules=f.with_suffix('.json')
        atomic(rules,schema)
        cmd=[exe,'-m',model,'-ngl','0','-t','7','-c','4096','-n','1900','--no-display-prompt','--no-conversation','--no-escape','--simple-io','--temp','0.45','-jf',rules,'-f',f]
        r=subprocess.run(cmd,capture_output=True,timeout=420,creationflags=0x08000000)
        if r.returncode:raise RuntimeError('llama.cpp avslutades med kod '+str(r.returncode))
        raw=r.stdout.decode('utf8','replace')
        data=json.JSONDecoder().raw_decode(raw[raw.index('{'):])[0]
        jsonschema.validate(data,schema)
    progress(.94,'Kontrollerar scener och tider')
    if chosen:target.update(data['shots'][0])
    else:
        shots=[]
        for i,s in enumerate(data['shots']):
            if i<len(old) and old[i].get('locked'):shots.append(old[i]);continue
            shots.append(dict(id=uuid.uuid4().hex,duration=duration/count,sourceType='text',sourceAssetId=None,sourceIn=0,referenceIds=[],seed=100+i,**s))
        shots.extend(s for s in old[count:] if s.get('locked'))
        remaining=duration-sum(s['duration'] for s in shots if s.get('locked'))
        free=[s for s in shots if not s.get('locked')]
        if free and remaining<=0:raise ValueError('Låsta scener tar hela speltiden.')
        for s in free:s['duration']=remaining/len(free)
        project.update(version=1,projectId=project.get('projectId') or uuid.uuid4().hex,title=data['title'],language=lang,summary=data['summary'],characters=[data['character']],locations=[data['location']],style=project.get('style','Filmisk realism'),aspectRatio=project.get('aspectRatio','16:9'),fps=project.get('fps',24),shots=shots)
    return project_data(project)
if __name__=='__main__':
    p=dict(language='sv',duration=12,text='I ett rum hittar en man en nyckel. Han lyfter handen. Rummet blir en slottssal och tröjan en blå rock. Avsluta med utsikt över ett vintrigt slott.')
    t=time.monotonic()
    pr=screenplay(p)
    atomic(H/'reports/story.json',pr)
    print(time.monotonic()-t,pr)
    pr['shots'].reverse()
    pr['shots'][0]['locked']=True
    new=screenplay(dict(**p,project=pr,shotId=pr['shots'][1]['id']))
    assert new['shots'][0]==pr['shots'][0] and new['shots'][1]!=pr['shots'][1] and new['shots'][2]==pr['shots'][2]
    atomic(H/'reports/story-revised.json',new)
    print('OK',time.monotonic()-t)
