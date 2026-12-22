from packages import *
from compute import gpu,environment
import subprocess,zipfile
TOOLS={
'ffmpeg':dict(size=119467219,url='https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip',sha256='b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd',license='GPL, se FFmpeg-bygget',reuse='bootstrap/ffmpeg.zip'),
'comfy':dict(size=14003970,url='https://codeload.github.com/Comfy-Org/ComfyUI/zip/81ede5430d11d1b4020e8bf0d84fbf990896696e',sha256='2cfbd899f0dc2a5ad3f5ed7102c6b21ddc6ed942dc4127579513f2600e3f30b6',license='GPL-3.0',reuse='bootstrap/comfy.zip'),
'llama':dict(size=27726400,url='https://github.com/ggml-org/llama.cpp/releases/download/b13525/llama-b13525-bin-win-cpu-x64.zip',sha256='efbf88ad0acd55fb7c34109fd4a0cf3b29c7b68aa9da56e6943f53456c8185a2',license='MIT',reuse='tools/speech/llama-b13525.zip')}
def install_tool(name,offline):
    meta=TOOLS[name]
    archive=L/meta['reuse']
    if not check(archive,meta):
        archive=H/'runtime'/f'{name}.zip'
        download(meta,archive,offline)
    target=H/('tools' if name=='ffmpeg' else 'tools/llama' if name=='llama' else 'runtime/ComfyUI')
    target.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for member in z.infolist():
            if member.is_dir():continue
            base=Path(member.filename).name
            if name=='ffmpeg' and base not in ['ffmpeg.exe','ffprobe.exe']:continue
            if name=='llama' and not (base.startswith(('LICENSE','ggml','libomp','llama','mtmd')) and (base.endswith(('.dll','llama-completion.exe')) or base.startswith('LICENSE'))):continue
            file=target/(Path(*Path(member.filename).parts[1:]) if name=='comfy' else base)
            if not file.resolve().is_relative_to(target.resolve()):raise ValueError('Ogiltig verktygssökväg')
            file.parent.mkdir(parents=True,exist_ok=True)
            data=z.read(member)
            if file.is_file() and hashlib.sha256(file.read_bytes()).digest()==hashlib.sha256(data).digest():continue
            tmp=file.with_name(file.name+'.part')
            tmp.write_bytes(data)
            tmp.replace(file)
def runtime(offline):
    errors=[]
    for name in ('ffmpeg','llama','comfy'):
        try:
            progress('Installerar',name)
            install_tool(name,offline)
        except Exception as e:
            errors.append(name+' '+str(e))
    try:
        if not gpu().is_file():
            if offline:raise RuntimeError('GPU-miljön saknas offline')
            space(13*1024**3)
            uv=H/'tools/uv.exe'
            dest=H/'runtime/gpu'
            subprocess.run([uv,'venv','--python',sys.executable,dest],check=True)
            pkgs=(BASE/'gpu.lock').read_text('utf8').splitlines()
            core=[p for p in pkgs if p.split('==')[0] in ('torch','torchaudio','torchvision')]
            common=[uv,'pip','install','--only-binary=:all:','--python',dest/'Scripts/python.exe']
            subprocess.run([*common,'--no-deps','--index-url','https://download.pytorch.org/whl/cu130',*core],check=True)
            subprocess.run([*common,'-r',BASE/'gpu.lock'],check=True)
        progress('Kontrollerar','CUDA, matrisprodukt, konvolution, FP16 och BF16')
        subprocess.run([gpu(),'-B',BASE/'hardware.py'],env=environment(),check=True,timeout=240)
    except Exception as e:errors.append('CUDA '+str(e))
    atomic(H/'reports/tools.json',TOOLS)
    return errors
if __name__=='__main__':
    init()
    for name in TOOLS:install_tool(name,True)
    atomic(H/'reports/tools.json',TOOLS)
