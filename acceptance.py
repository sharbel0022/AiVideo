from packages import *
import subprocess
from compute import environment
def call(*args):
    subprocess.run([sys.executable,'-B',*map(str,args)],env=environment(),cwd=BASE,check=True)
def source_demo():
    if not (H/'exports/demo/original.mp4').is_file():call('demo.py','--source')
def verify_one(group):
    if group in ('A','B','C','F'):source_demo()
    if group=='A':call('segment.py')
    if group=='B':
        call('-c',"from trial import demo;demo('vace',17,448,256,True,22)")
        call('demo_vace.py')
    if group=='C':call('bilder.py')
    if group=='D':call('writer.py')
    if group in ('E1','E2'):call('voices.py')
    if group=='F':
        call('-c',"from trial import demo;demo('t2v',33,512,288,False,24)")
        call('-c',"from trial import demo;demo('i2v',33,640,352,True,24)")
def finalize(refresh=False):
    if refresh or not (H/'exports/demo/project.json').exists():
        call('demo.py','--reuse')
    from report import build
    build()
