"""Runs inside the CUDA interpreter, isolated from the web application."""
from pathlib import Path
import sys,json,time
import torch,numpy as np
from transformers import Sam2VideoModel,Sam2VideoProcessor

@torch.inference_mode()
def segment(root,directory):
    t=time.monotonic()
    dtype=torch.bfloat16
    processor=Sam2VideoProcessor.from_pretrained(root,local_files_only=True)
    model=Sam2VideoModel.from_pretrained(root,local_files_only=True).to(device='cuda',dtype=dtype).eval()
    data=json.loads((directory/'inputs.json').read_text('utf8'))
    frames=np.load(directory/'frames.npy',allow_pickle=False)
    n,h,w,_=frames.shape
    layers={}
    for layer,entries in data.items():
        session=processor.init_video_session(video=list(frames),inference_device='cuda',video_storage_device='cpu',processing_device='cpu',dtype=dtype)
        preds=np.zeros((n,h,w),np.uint8)
        for args in entries:
            if 'input_masks' in args:args['input_masks']=np.load(directory/args['input_masks'],allow_pickle=False)[None]
            processor.add_inputs_to_inference_session(inference_session=session,obj_ids=1,**args)
            model(inference_session=session,frame_idx=args['frame_idx'])
        first=entries[0]['frame_idx']
        for reverse in [False,True]:
            if first==0 and reverse:continue
            for pred in model.propagate_in_video_iterator(inference_session=session,start_frame_idx=first,reverse=reverse):
                mask=processor.post_process_masks([pred.pred_masks.cpu().float()],original_sizes=[[h,w]])[0]
                preds[int(pred.frame_idx)]=mask.squeeze().numpy().astype(np.uint8)*255
        layers[layer]=preds
        del session
    np.savez(directory/'masks.npz',**layers)
    stats=dict(seconds=time.monotonic()-t,peakTorchBytes=torch.cuda.max_memory_allocated(),frames=n,first=first,coverage={k:[round(float(np.mean(f>0)),4) for f in v] for k,v in layers.items()})
    (directory/'metrics.json').write_text(json.dumps(stats))
if __name__=='__main__':
    try:
        segment(sys.argv[1],Path(sys.argv[2]))
    except (torch.cuda.OutOfMemoryError,MemoryError):
        sys.exit(42)  # parent starts a fresh process for a shorter window
