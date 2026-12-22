from pathlib import Path
import os,json,sys,subprocess,time,shutil,platform,ctypes
H=Path(os.environ.get("FILMSTUDIO_HOME") or Path(__file__).parent).resolve()
def hardware():
    mem=(ctypes.c_ulonglong*8)(64)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(mem)
    result=dict(os=platform.platform(),ram=mem[1],ramFree=mem[2],diskFree=shutil.disk_usage(H).free)
    try:
        cols=['name','driver_version','memory.total','memory.free','compute_cap']
        values=subprocess.check_output(['nvidia-smi','--query-gpu='+','.join(cols),'--format=csv,noheader,nounits'],text=True,timeout=10).splitlines()[0].split(', ')
        result.update(dict(zip(cols,values)))
    except Exception as e:result["gpuError"]=str(e)
    return result
def test():
    r=hardware()
    import torch,torchvision,torchaudio
    t=time.monotonic()
    torch.backends.cudnn.allow_tf32=False
    torch.backends.cuda.matmul.allow_tf32=False
    torch.manual_seed(42)
    a=torch.randn(512,512)
    b=torch.randn(512,512)
    x=torch.randn(2,3,128,128)
    w=torch.randn(16,3,3,3)
    conv=torch.nn.functional.conv2d
    ma=(a.cuda() @ b.cuda()).cpu()
    co=conv(x.cuda(),w.cuda()).cpu()
    torch.cuda.synchronize()
    torch.testing.assert_close(ma,a@b,atol=2e-4,rtol=1e-4)
    torch.testing.assert_close(co,conv(x,w),atol=1e-4,rtol=1e-4)
    for dtype in (torch.float16,torch.bfloat16):
        ag=a.cuda().to(dtype)
        bg=b.cuda().to(dtype)
        torch.testing.assert_close((ag@bg).cpu().float(),(ag.cpu().float()@bg.cpu().float()),atol=0.4,rtol=.01)
    torch.cuda.synchronize()
    r.update(python=sys.version.split()[0],torch=torch.__version__,vision=torchvision.__version__,audio=torchaudio.__version__,cuda=torch.version.cuda,capability=torch.cuda.get_device_capability(),maxMatrixError=float((ma-a@b).abs().max()),maxConvError=float((co-conv(x,w)).abs().max()),fp16=True,bf16=True,peakTorchBytes=torch.cuda.max_memory_allocated(),seconds=time.monotonic()-t)
    (H/'reports').mkdir(exist_ok=True)
    (H/'reports/hardware.json').write_text(json.dumps(r,indent=2),encoding='utf-8')
    print(json.dumps(r))
if __name__=="__main__":test()
