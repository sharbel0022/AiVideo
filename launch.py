from packages import *
import webbrowser,subprocess,threading,socket,secrets,argparse,html
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import requests,psutil
from compute import environment,gpu
from hardware import hardware
VERSION='1.1.0'
INSTANCE=H/'runtime/instance.json'
def offline():
    os.environ.update(environment())
    os.environ['FILMSTUDIO_OFFLINE']='1'
    os.environ['PYTHONPATH']=str(BASE/'private_runtime')
    sys.path.insert(0,os.environ['PYTHONPATH'])
    import sitecustomize
def running():
    record=read(INSTANCE,{})
    try:
        process=psutil.Process(record['pid'])
        if abs(process.create_time()-record['created'])>.1:return
        if not any(Path(s).name=='launch.py' for s in process.cmdline()):return
        url='http://127.0.0.1:'+str(int(record['port']))
        r=requests.get(url+'/health',timeout=2).json()
        if r.get('service')=='Filmverkstan' and r.get('ok'):return url
    except (OSError,ValueError,psutil.Error,KeyError,requests.RequestException):pass
def stop(url):
    token=requests.get(url+'/api/state',timeout=12).json()['token']
    requests.post(url+'/api/stop',headers={'X-Session':token},json={},timeout=5).raise_for_status()
    for _ in range(100):
        if not INSTANCE.exists():return
        time.sleep(.15)
    raise RuntimeError('Väntar fortfarande på att renderingskön ska stängas.')
def browser(url):
    if os.environ.get('FILMSTUDIO_NO_BROWSER')!='1':webbrowser.open(url)
def bind_sock():
    sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
    try:sock.bind(('127.0.0.1',8765))
    except OSError:sock.bind(('127.0.0.1',0))
    return sock
class InstallerPage(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def allowed(self):
        host=f'127.0.0.1:{self.server.server_port}'
        return self.headers.get('Host')==host and self.headers.get('Origin','http://'+host)=='http://'+host
    def do_GET(self):
        if not self.allowed():self.send_error(403);return
        p=read(H/'logs/install.json',{})
        plan=read(H/'logs/plan.json',{})
        label=html.escape(p.get('file',''))
        state=html.escape(p.get('phase','Förbereder installation'))
        token=self.server.token
        total=p.get('total') or 1
        data=f"""<!doctype html><html lang="sv"><meta charset=utf-8><meta http-equiv=refresh content="3"><title>Filmverkstan · Installerar</title>
        <style>body{{background:#14171d;color:#eef3f6;font:18px system-ui;max-width:680px;margin:12vh auto}}progress{{width:100%;accent-color:#72e6bb}}button{{padding:12px;margin:6px;border-radius:10px}}form{{display:inline}}</style>
        <h1>Filmverkstan</h1><h2>{state}</h2><p>{label}</p><progress value="{p.get('bytes',0)}" max="{total}"></progress>
        <p>{p.get('bytes',0):,} av {p.get('total',0):,} byte · {p.get('speed',0)/1e6:.1f} MB/s</p>
        <p>Datamapp {html.escape(str(H))} · {shutil.disk_usage(H).free/2**30:.1f} GiB ledigt.</p>
        <p>Modellfiler från vald revision. Python, verktyg och den isolerade GPU-miljön räknas separat.</p>
        <p>Från start återstod {plan.get('remaining',0)/1e9:.2f} GB. Modellstorlek {plan.get('installedSize',0)/1e9:.2f} GB. Temporär fil högst {plan.get('temporaryMax',0)/1e9:.2f} GB. Reserv 19 GiB.</p>
        <form method=post action="/{token}/cancel"><button>Avbryt hämtning</button></form>
        <form method=post action="/{token}/resume"><button>Återuppta</button></form></html>"""
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('X-Frame-Options','DENY')
        self.end_headers();self.wfile.write(data.encode())
    def do_POST(self):
        if not self.allowed() or self.path not in ['/'+self.server.token+'/'+x for x in ('cancel','resume')]:self.send_error(403);return
        flag=H/'logs/cancel'
        if self.path.endswith('/cancel'):flag.touch()
        else:flag.unlink(missing_ok=True)
        self.send_response(303);self.send_header('Location','/');self.end_headers()
def setup(args):
    from setup_runtime import runtime
    from acceptance import verify_one,finalize
    page=ThreadingHTTPServer(('127.0.0.1',0),InstallerPage)
    page.token=secrets.token_urlsafe(24)
    threading.Thread(target=page.serve_forever,daemon=True).start()
    url=f'http://127.0.0.1:{page.server_port}'
    print('Installation',url,flush=True)
    (H/'logs/cancel').unlink(missing_ok=True)
    progress('Startar')
    browser(url)
    try:
        errors=runtime(args.offline)
        try:
            from vision_pose import ensure_models
            ensure_models(install=not args.offline)
        except Exception as e:
            errors.append('Valfria modeller för ansikte och pose · '+str(e)[:200])
        while True:
            try:errors+=install(offline=args.offline);break
            except InterruptedError:
                progress('Avbruten. Välj Återuppta eller stäng med Ctrl+C.')
                while (H/'logs/cancel').exists():time.sleep(.7)
        from engines import models
        if not args.offline:os.environ.update(environment())
        for m in models():
            if m['id']=='G' or not m['installed'] or (m['ready'] and not args.test):continue
            try:
                progress('Självtest',m['name'])
                verify_one(m['id'])
            except Exception as e:errors.append(m['name']+' '+str(e)[:360])
        try:finalize(refresh=args.test or not (H/'exports/demo/verify.json').exists())
        except Exception as e:errors.append('Demo '+str(e)[:350])
        atomic(H/'reports/setup.json',dict(errors=errors,version=VERSION))
        if errors:print('Delvis',errors)
        if (H/'tools/ffmpeg.exe').exists():atomic(H/'runtime/installed.json',dict(version=VERSION,time=time.time()))
        return errors
    finally:page.shutdown();page.server_close()
def serve():
    import uvicorn
    from server import app
    sock=bind_sock()
    port=sock.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    srv=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,access_log=False,log_level='warning',proxy_headers=False))
    app.state.server=srv
    def opened():
        for _ in range(180):
            if srv.started:
                try:
                    if requests.get(url+'/health',timeout=2).json()['ok']:
                        atomic(INSTANCE,dict(pid=os.getpid(),port=port,created=psutil.Process().create_time(),
                                             version=VERSION,offline=os.getenv('FILMSTUDIO_OFFLINE')=='1'))
                        print('Filmverkstan är igång',url,flush=True)
                        browser(url);return
                except requests.RequestException:pass
            if srv.should_exit:return
            time.sleep(.5)
    threading.Thread(target=opened,daemon=True).start()
    try:srv.run(sockets=[sock])
    finally:INSTANCE.unlink(missing_ok=True);sock.close()
def main():
    parser=argparse.ArgumentParser(description='Filmverkstan')
    for key in ('doctor','stop','repair','offline','test','no-browser'):
        parser.add_argument('--'+key,action='store_true')
    args=parser.parse_args()
    init()
    os.environ['FILMSTUDIO_HOME']=str(H)
    os.environ['NO_PROXY']='localhost,127.0.0.1'
    if args.no_browser:os.environ['FILMSTUDIO_NO_BROWSER']='1'
    if args.offline:offline()
    if not args.stop:
        from studio_jobs import director_status
        status=director_status(H)
        print('Regi ·',status.get('cliVersion') or 'lokalt läge',
              '· ChatGPT',status.get('chatgpt',False),'· API',status.get('api',False),flush=True)
        info=hardware()
        print('GPU ·',info.get('name','okänd'),'· ledigt VRAM',info.get('memory.free','?'),'MiB',
              '· ledigt diskutrymme',info['diskFree']//1024**3,'GiB',flush=True)
    if args.doctor:
        from engines import models
        print(json.dumps(dict(system=hardware(),models=models(),version=VERSION,server=running()),ensure_ascii=False,indent=2))
        subprocess.run([gpu(),'-B',BASE/'hardware.py'],env=environment(),check=True)
        return
    url=running()
    if args.stop:
        if url:stop(url)
        else:print('Ingen aktiv instans för denna mapp.')
        return
    if url:
        if args.offline and not read(INSTANCE,{}).get('offline'):
            raise RuntimeError('Studion är redan igång med nätverk. Spara arbetet och stäng med start.cmd --stop före offlinestart.')
        if args.repair or args.test:raise RuntimeError('Stäng den aktiva instansen med start.cmd --stop före underhåll.')
        print('Redan igång',url);browser(url);return
    with lock(H/'runtime/instance.lock'):
        if not (H/'runtime/installed.json').exists() or args.repair or args.test:
            if args.offline and not (H/'runtime/installed.json').exists():raise RuntimeError('Första installationen kräver anslutning.')
            errors=setup(args)
            if args.test:
                test_env=dict(os.environ,TEMP=str(H/'cache'),TMP=str(H/'cache'))
                code=subprocess.call([sys.executable,'-B','-m','pytest','-p','no:cacheprovider','tests','-q'],cwd=BASE,env=test_env)
                return int(bool(code or errors))
        if not (BASE/'dist/index.html').exists():raise RuntimeError('Gränssnittsbygget saknas i dist.')
        serve()
if __name__=='__main__':
    try:sys.exit(main())
    except KeyboardInterrupt:print('Avslutat.')
    except Exception as e:
        print('Kunde inte starta Filmverkstan.',str(e),file=sys.stderr)
        sys.exit(1)
