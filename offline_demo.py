"""Run a new, empty-cache production demo in a separate app-owned home.
Only the pinned weights, local tools and immutable software are shared."""
from packages import *
import subprocess,uuid
from datetime import datetime
import psutil
def fresh():
    root=H/'runtime'/('offline-'+uuid.uuid4().hex[:8])
    root.mkdir()
    t=time.monotonic()
    env=dict(os.environ,FILMSTUDIO_HOME=str(root),FILMSTUDIO_OFFLINE='1',FILMSTUDIO_QA_WEIGHTS='1',PYTHONPATH=str(BASE/'private_runtime'),PYTHONUTF8='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',DO_NOT_TRACK='1',NO_PROXY='127.0.0.1,localhost')
    for folder in ('cache','models','tools','logs','exports/demo','data','reports','runtime'):
        (root/folder).mkdir(exist_ok=True,parents=True)
    for exe in ['ffmpeg.exe','ffprobe.exe']:
        shutil.copyfile(H/'tools'/exe,root/'tools'/exe)
    for f in FILES:
        if f['group']!='E2':continue
        dst=root/'models'/f['target']
        dst.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(source(f),dst)
    assert not list((root/'cache').iterdir())
    steps=[]
    def call(*args):
        start=time.monotonic()
        print('Start',args,flush=True)
        proc=subprocess.run([sys.executable,'-B',*args],cwd=BASE,env=env,timeout=1400)
        steps.append(dict(tool=args[0],code=proc.returncode,seconds=round(time.monotonic()-start,3)))
        if proc.returncode:raise RuntimeError('Fel i '+args[0])
    try:
        call('demo.py','--source')
        call('voices.py')
        call('-c',"from trial import demo;demo('vace',17,448,256,True,22)")
        call('demo_vace.py')
        call('-c',"from trial import demo;demo('i2v',33,640,352,True,24)")
        call('-c',"from bilder import verify;verify(True)")
        call('demo.py','--reuse')
        call('-c',"from fastapi.testclient import TestClient; from server import app; client=TestClient(app); client.__enter__(); r=client.get('/api/state',headers={'Host':'127.0.0.1'}); assert r.status_code==200 and len(r.json()['projects'][0]['shots'])==3;client.__exit__(None,None,None)")
    finally:
        events=[json.loads(line) for line in (root/'logs/offline.ndjson').read_text('utf8').splitlines()]
        d=dict(time=datetime.now().astimezone().isoformat(),folder=root.name,emptyCache=True,python=events,blocked=sum(x['event'].startswith('blocked_') for x in events),nativeIsolated=False,steps=steps,seconds=time.monotonic()-t,verify=read(root/'exports/demo/verify.json',{}))
        atomic(H/'reports/offline.json',d)
        print('Tid',d['seconds'],steps)
if __name__=='__main__':fresh()
