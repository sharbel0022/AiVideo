"""Per-process Python network restrictions. No OS settings are changed."""
import os,sys,ipaddress,time
if os.environ.get('FILMSTUDIO_OFFLINE')=='1':
    log=os.path.join(os.environ['FILMSTUDIO_HOME'],'logs','offline.ndjson')
    def record(event):
        with open(log,'a',encoding='utf8') as f:f.write('{"pid":%d,"time":%.4f,"event":"%s"}\n'%(os.getpid(),time.time(),event))
    def check(event,args):
        if event not in ('socket.connect','socket.sendto','socket.getaddrinfo','socket.gethostbyname'):return
        host=args[0] if event.startswith('socket.get') else args[-1]
        if isinstance(host,tuple):host=host[0]
        if host is None or host in ('localhost','127.0.0.1','::1'):return
        try:
            if ipaddress.ip_address(host).is_loopback:return
        except ValueError:pass
        record('blocked_'+event)
        raise PermissionError('Filmverkstan körs offline. Endast loopback är tillåten.')
    record('python_offline')
    sys.addaudithook(check)
