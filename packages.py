from pathlib import Path
import json,os,msvcrt,contextlib,time,hashlib,shutil,sys,re
BASE=Path(__file__).resolve().parent
H=Path(os.environ.get("FILMSTUDIO_HOME") or BASE).resolve()
L=Path(os.environ.get('FILMSTUDIO_REUSE') or Path.home()/'AppData/Local/LocalStudio')
FILES=json.loads((BASE/'models.lock.json').read_text('utf8'))
def init():
    for sub in ('runtime','cache','tools','data','logs','exports/demo','reports','models'):
        (H/sub).mkdir(exist_ok=True,parents=True)
def source(f):
    for p in (H/'models'/f['target'], L/'models'/f['target']):
        if p.is_file() and p.stat().st_size==f['size']:return p
    return H/'models'/f['target']
def atomic(p,d):
    t=p.with_name(p.name+str(os.getpid())+'.tmp')
    t.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
    for _ in range(10):
        try:t.replace(p);return
        except PermissionError:time.sleep(.1)
    t.replace(p)
def read(p,default):
    try:return json.loads(p.read_text('utf8'))
    except (ValueError,OSError):return default
def progress(phase,fn='',count=0,size=0,speed=0):
    d=dict(phase=phase,file=fn,bytes=count,total=size,speed=round(speed),time=time.time())
    print(phase,fn,count,'/',size,round(speed/1e6,1),'MB/s',flush=True)
    atomic(H/'logs/install.json',d)
@contextlib.contextmanager
def lock(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as handle:
        handle.seek(0)
        try:msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:raise RuntimeError('Filen används av en annan installation.')
        try:yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
def check(path,f):
    if not path.is_file() or path.stat().st_size!=f['size']:return False
    h=hashlib.sha256() if f.get('sha256') else hashlib.sha1(f"blob {f['size']}\0".encode())
    with path.open('rb') as r:
        while chunk:=r.read(4*1024**2):h.update(chunk)
    return h.hexdigest()==(f.get('sha256') or f['git'])
def space(remaining,free=None):
    if free is None:free=shutil.disk_usage(H).free
    if free-remaining < 19*1024**3:raise OSError('För lite utrymme för filen, 4 GiB arbetsyta och 15 GiB reserv.')
def download(f,dest,offline=False):
    import requests
    dest.parent.mkdir(parents=True,exist_ok=True)
    part=dest.with_name(dest.name+'.part')
    meta=dest.with_name(dest.name+'.revision')
    sig=f.get('sha256') or f['git']
    with lock(dest.with_name(dest.name+'.lock')):
        if check(dest,f):return
        if offline:raise RuntimeError('Filen saknas eller är skadad i offlineläge')
        for attempt in range(3):
            try:
                n=part.stat().st_size if part.exists() and meta.exists() and meta.read_text()==sig else 0
                if n==f['size'] and check(part,f):part.replace(dest);return
                if n>=f['size']:n=0
                if not n:
                    part.write_bytes(b'')
                    meta.write_text(sig)
                space(f['size']-n)
                with requests.get(f['url'],stream=True,headers={'Accept-Encoding':'identity',**({'Range':f'bytes={n}-'} if n else {})},timeout=(12,90)) as r:
                    r.raise_for_status()
                    if r.status_code==200:n=0
                    elif r.status_code!=206 or r.headers.get('Content-Range')!=f"bytes {n}-{f['size']-1}/{f['size']}":raise ValueError('Ogiltigt byteintervall')
                    t=last=time.monotonic()
                    start=n
                    progress('Hämtar',dest.name,n,f['size'])
                    with part.open('ab' if n else 'wb') as w:
                        for chunk in r.iter_content(2**20):
                            if (H/'logs/cancel').exists():raise InterruptedError('Avbruten, starta igen för att fortsätta')
                            n+=len(chunk)
                            if n>f['size']:raise ValueError('Fel filstorlek')
                            w.write(chunk)
                            now=time.monotonic()
                            if now-last>=2:
                                progress('Hämtar',dest.name,n,f['size'],(n-start)/(now-t))
                                last=now
                if not check(part,f):
                    if n>=f['size']:meta.write_text('invalid')
                    raise ValueError('Kontrollsumman eller längden stämmer inte')
                if dest.exists():dest.replace(dest.with_name(dest.name+'.previous-'+str(time.time_ns())))
                part.replace(dest)
                return
            except InterruptedError:raise
            except Exception as exc:
                why=type(exc).__name__+(' '+str(exc)[:96] if not isinstance(exc,requests.RequestException) else ' '+str(getattr(exc.response,'status_code','')))
                progress('Fel '+why,dest.name)
                if attempt==2:raise RuntimeError(why) from None
                time.sleep(2**attempt)
def install(group=None,offline=False):
    init()
    fs=[f for f in FILES if f['group']==group or (not group and f['group']!='G')]
    summary={'volume':str(H),'remaining':sum(max(0,f['size']-(p.with_name(p.name+'.part').stat().st_size if p.with_name(p.name+'.part').is_file() else 0)) for f in fs if not (p:=source(f)).exists() or p.stat().st_size!=f['size']),'installedSize':sum(f['size'] for f in fs),'temporaryMax':max(f['size'] for f in fs),'reserve':19*1024**3,'free':shutil.disk_usage(H).free}
    print(summary,flush=True)
    atomic(H/'logs/plan.json',summary)
    record=read(H/'reports/files.json',{})
    errors=[]
    for f in fs:
        try:
            path=source(f)
            progress('Verifierar',path.name)
            if not check(path,f):
                path=H/'models'/f['target']
                download(f,path,offline)
            record[f['target']]={**f,'verified':True,'verification':'SHA256' if f['sha256'] else 'Git blob','path':str(path),'mtime':path.stat().st_mtime_ns}
            atomic(H/'reports/files.json',record)
        except InterruptedError:raise
        except Exception as e:
            errors.append(f['target']+' '+str(e))
            progress('Fel',errors[-1])
    progress('Klar' if not errors else 'Delvis',', '.join(errors))
    return errors
if __name__=='__main__':sys.exit(bool(install()))
