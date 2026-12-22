from pathlib import Path
import threading,hashlib,sys,os
import pytest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import packages as pkg
from engines import windows
from launch import bind_sock
import socket
def test_space():
    with pytest.raises(OSError):pkg.space(1,19*2**30)
    pkg.space(1000,20*2**30)
def test_port():
    with socket.socket() as busy:
        try:busy.bind(('127.0.0.1',8765))
        except OSError:pass
        with bind_sock() as sock:assert sock.getsockname()[1]!=8765
def test_segment_edges():
    for count in range(1,200):
        spans=list(windows(count,17))
        assert spans[-1][1]==count and spans[0][0]==0
        assert sum(b-a for a,b in spans)-4*(len(spans)-1)==count
@pytest.mark.parametrize('mode',['resume','ignore','wrong','broken','old'])
def test_files(monkeypatch,tmp_path,mode):
    payload=b'Filmverkstan'*10000
    seen=[]
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            start=int(self.headers.get('Range','bytes=0-')[6:-1])
            seen.append(start)
            if mode=='ignore':start=0
            self.send_response(206 if start else 200)
            if start:self.send_header('Content-Range',f'bytes {start+(mode=="wrong")}-{len(payload)-1}/{len(payload)}')
            self.end_headers();self.wfile.write(payload[start:])
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as web:
        threading.Thread(target=web.serve_forever,daemon=True).start()
        path=tmp_path/'Åäö första prov'
        monkeypatch.setattr(pkg,'H',path)
        monkeypatch.setenv('NO_PROXY','127.0.0.1')
        pkg.init()
        f={'url':f'http://127.0.0.1:{web.server_port}/data','size':len(payload),'sha256':hashlib.sha256(payload).hexdigest()}
        dest=path/'test.bin'
        (path/'test.bin.revision').write_text('v0' if mode=='old' else f['sha256'])
        (path/'test.bin.part').write_bytes(payload[:901])
        if mode=='broken':f['sha256']='1'*64
        if mode in ('wrong','broken'):
            with pytest.raises(RuntimeError):pkg.download(f,dest)
            assert not dest.exists()
        else:
            pkg.download(f,dest)
            pkg.download(f,dest,True)
            assert dest.read_bytes()==payload
            assert seen==[0 if mode=='old' else 901]
        web.shutdown()
def test_offline_guard(tmp_path,monkeypatch):
    import subprocess
    (tmp_path/'logs').mkdir()
    env=dict(os.environ,FILMSTUDIO_HOME=str(tmp_path),FILMSTUDIO_OFFLINE="1",PYTHONPATH=str(pkg.BASE/'private_runtime'))
    # Only an unrouteable test address is passed, using the audit event directly.
    r=subprocess.run([sys.executable,'-c',"import sys;sys.audit('socket.connect',None,('192.0.2.1',443))"],env=env,capture_output=True)
    assert r.returncode and b'PermissionError' in r.stderr
    assert 'blocked_socket.connect' in (tmp_path/'logs/offline.ndjson').read_text()
