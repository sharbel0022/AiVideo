"""Verify the installed local app, every report link and the MP4 bytes, without printing a session."""
from packages import H, read, atomic
from datetime import datetime
import hashlib, requests, re
from urllib.parse import urljoin, urlsplit, unquote
from pathlib import Path
import sys
def verify():
    port=read(H/'runtime/instance.json',{})['port']
    root=f'http://127.0.0.1:{port}'
    client=requests.Session()
    client.trust_env=False
    def fetch(url):
        assert url.startswith(root+'/')
        res=client.get(url,timeout=25)
        res.raise_for_status()
        return res
    assert fetch(root+'/health').json()['ok']
    state=fetch(root+'/api/state').json()
    print('Kö',[(x['kind'],x['status']) for x in state['jobs'][:4]])
    ready={m['id']:m['ready'] for m in state['models']}
    print('Motorer',ready,'medier',len(state['assets']))
    assert all(ready[k] for k in ['A','B','C','D','E1','E2','F'])
    assert any(p['title']=='Nyckeln till slottet' for p in state['projects'])
    pages=[root+'/',root+'/reports/latest.html']
    links=set()
    for page in pages:
        site=fetch(page).text
        links.update(urljoin(page,x) for x in re.findall(r'(?:src|poster|href)="([^"]+)"',site))
    for url in sorted(links):
        res=fetch(url)
        assert len(res.content)>0
        if url.endswith('/movie.mp4'):
            movie=hashlib.sha256(res.content).hexdigest()
            assert movie==read(H/'reports/playback.json',{})['movie']['sha256']
        if url.endswith('/latest.json'):
            assert res.json()['results']['system']['python']['status']=='Godkänt'
    copy=Path(sys.argv[1]) if len(sys.argv)>1 else H
    local=(copy/'reports/latest.html')
    html=local.read_text('utf8')
    base=re.search(r'<base href="([^"]+)"',html)
    urls=re.findall(r'(?:src|poster|href)="([^"]+)"',html)
    for x in urls:
        path=Path(unquote(urlsplit(urljoin(base[1] if base else local.as_uri(),x)).path).lstrip('/'))
        assert path.exists(),str(path)
    files=[f for f in copy.rglob('*') if f.is_file() and f.name!='home.txt' and 'reports' not in f.relative_to(copy).parts] if copy!=H else []
    mismatch=[str(f.relative_to(copy)) for f in files if (H/f.relative_to(copy)).read_text('utf8').strip()!=f.read_text('utf8').strip()]
    assert not mismatch,mismatch
    result=dict(time=datetime.now().astimezone().isoformat(),live=root,verifiedLinks=len(links),offlineLinks=len(urls),ready=ready,matchingFiles=len(files),movieSha256=movie)
    print(result)
    atomic(H/'reports/delivery.json',result)
if __name__=='__main__':verify()
