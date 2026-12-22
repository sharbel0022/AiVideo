from packages import *
import subprocess,threading,uuid,psutil,socket
import requests
from websockets.sync.client import connect

def gpu():
    py=H/'runtime/gpu/Scripts/python.exe'
    return py if py.exists() else L/'gpu130/Scripts/python.exe'
def environment():
    return dict(os.environ,PYTHONUTF8='1',HF_HUB_DISABLE_TELEMETRY='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',DO_NOT_TRACK='1',HF_HOME=str(H/'cache/hf'),TORCH_HOME=str(H/'cache/torch'),PYTHONDONTWRITEBYTECODE='1',NO_PROXY='127.0.0.1,localhost',PATH=str(H/'tools')+os.pathsep+os.environ.get('PATH',''))
class Meter:
    def __init__(self):
        self.started=time.monotonic()
        self.data={'peakVRAM':0,'peakSystemRAM':0,'peakWorkersRSS':0,'minAvailable':psutil.virtual_memory().available}
        self.done=threading.Event()
        self.th=threading.Thread(target=self.sample,daemon=True)
        self.th.start()
    def sample(self):
        try:
            import pynvml as nv
            nv.nvmlInit()
            card=nv.nvmlDeviceGetHandleByIndex(0)
        except Exception:card=None
        while not self.done.is_set():
            m=psutil.virtual_memory()
            self.data['peakSystemRAM']=max(self.data['peakSystemRAM'],m.total-m.available)
            self.data['minAvailable']=min(self.data['minAvailable'],m.available)
            try:
                if card:self.data['peakVRAM']=max(self.data['peakVRAM'],nv.nvmlDeviceGetMemoryInfo(card).used)
                p=psutil.Process()
                rss=sum(x.memory_info().rss for x in [p,*p.children(recursive=True)])
                self.data['peakWorkersRSS']=max(self.data['peakWorkersRSS'],rss)
            except Exception:pass
            self.done.wait(.35)
    def finish(self):
        self.done.set()
        self.data['seconds']=round(time.monotonic()-self.started,3)
        return self.data

def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
class Comfy:
    def __init__(self):
        self.id=uuid.uuid4().hex
        self.root=H/'cache/inference'/self.id
        self.input=self.root/'input'
        self.input.mkdir(exist_ok=True,parents=True)
        self.proc=None
        self.session=requests.Session()
        self.session.trust_env=False
        self.url=f'127.0.0.1:{port()}'
        self.log=H/'logs'/('gpu-'+self.id+'.log')
    def get(self,path):
        r=self.session.get('http://'+self.url+path,timeout=12)
        r.raise_for_status()
        return r.json()
    def __enter__(self):
        import yaml
        src=H/'runtime/ComfyUI'
        if not (src/'main.py').is_file():src=L/'ComfyUI'
        paths={str(i):{'base_path':str(p),'diffusion_models':'diffusion_models','text_encoders':'text_encoders','vae':'vae'} for i,p in enumerate([H/'models',L/'models']+([BASE/'models'] if os.environ.get('FILMSTUDIO_QA_WEIGHTS')=='1' else [])) if p.exists()}
        conf=self.root/'weights.yaml'
        conf.write_text(yaml.safe_dump(paths),encoding='utf8')
        args=[gpu(),'-B',src/'main.py','--base-directory',self.root,'--listen','127.0.0.1','--port',self.url.split(':')[1],'--extra-model-paths-config',conf,'--disable-auto-launch','--disable-all-custom-nodes','--offline','--disable-assets','--disable-metadata','--reserve-vram','1.65','--fast-disk','--disable-pinned-memory','--use-pytorch-cross-attention','--cache-none','--preview-method','none']
        with self.log.open('wb') as log:
            self.proc=subprocess.Popen(args,cwd=src,env=environment(),stdout=log,stderr=subprocess.STDOUT,creationflags=0x08000000)
        for _ in range(220):
            if self.proc.poll()!=None:break
            try:
                if self.get('/system_stats').get('devices'):return self
            except requests.RequestException:pass
            time.sleep(.6)
        self.close()
        raise RuntimeError('Kunde inte starta lokal GPU-motor. Se '+self.log.name)
    def close(self):
        if self.proc and self.proc.poll()==None:
            try:self.session.post('http://'+self.url+'/interrupt',json={},timeout=1)
            except requests.RequestException:pass
            self.proc.terminate()
            try:self.proc.wait(10)
            except subprocess.TimeoutExpired:self.proc.kill()
    def __exit__(self,*a):self.close()
    def execute(self,g,progress=print):
        info=self.get('/object_info')
        for node in g.values():
            typ=node['class_type']
            if typ not in info:raise RuntimeError('Saknar ComfyUI-nod '+typ)
            spec=info[typ]['input']
            given=node['inputs']
            invalid=(set(spec.get('required',{}))-set(given))|(set(given)-set(spec.get('required',{}))-set(spec.get('optional',{})))
            if invalid:raise RuntimeError(f'{typ} utanför specifikation {invalid}')
            for key,v in given.items():
                opt=(spec.get('required',{})|spec.get('optional',{}))[key]
                choices=opt[0] if isinstance(opt[0],list) else opt[1].get('options',[]) if len(opt)>1 and isinstance(opt[1],dict) else []
                if choices and isinstance(v,str) and v not in choices:raise ValueError(f'{typ} saknar {key} {v}')
        prefix=uuid.uuid4().hex
        g['17']['inputs']['filename_prefix']=prefix
        with connect(f'ws://{self.url}/ws?clientId={self.id}',proxy=None,max_size=32*1024**2) as ws:
            start=time.time()
            r=self.session.post('http://'+self.url+'/prompt',json={'prompt':g,'client_id':self.id},timeout=30)
            if not r.ok:raise ValueError(r.text[:950])
            pid=r.json()['prompt_id']
            while time.time()-start<1800:
                if not self.proc or self.proc.poll()!=None:raise RuntimeError('GPU-arbetaren avslutades oväntat')
                if psutil.virtual_memory().available < 1550*2**20:raise MemoryError('För lite ledigt RAM')
                try:
                    msg=ws.recv(timeout=2)
                    if isinstance(msg,bytes):continue
                    ev=json.loads(msg)
                    d=ev.get('data',{})
                    if d.get('prompt_id')!=pid:continue
                    if ev['type']=='execution_error':raise RuntimeError(str(d.get('exception_message',''))[:650])
                    if ev['type']=='progress':progress(.1+.82*d['value']/max(1,d['max']),f"GPU {d['value']}/{d['max']}")
                    if ev['type']!='execution_success':continue
                except TimeoutError:pass
                h=self.get('/history/'+pid).get(pid,{})
                if h.get('status',{}).get('status_str')=='error':raise RuntimeError(str(h['status'])[:520])
                if not h.get('status',{}).get('completed'):continue
                out=[]
                for item in h['outputs']['17']['images']:
                    path=(self.root/'output'/item['filename']).resolve()
                    if path.parent!=self.root/'output' or not path.name.startswith(prefix) or path.stat().st_mtime<start-1:raise RuntimeError('Fel utdata')
                    out.append(path)
                if not out:raise RuntimeError('Inga bildrutor')
                return out
            raise TimeoutError('GPU-tidsgräns')
