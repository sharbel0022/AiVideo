from packages import *
def build(kind,w,h,n,prompt,seed,steps,reference=False):
    image=kind=='image'
    vace=kind=='vace'
    g={}
    def node(i,cls,**inputs):
        g[str(i)]={'class_type':cls,'inputs':inputs}
        return [str(i),0]
    unet='flux-2-klein-4b' if image else 'wan2.1_vace_1.3B_fp16' if vace else 'wan2.2_ti2v_5B_fp16'
    model=node(1,'UNETLoader',unet_name=unet+'.safetensors',weight_dtype='default')
    clip=node(2,'CLIPLoader',clip_name=('qwen_3_4b' if image else 'umt5_xxl_fp8_e4m3fn_scaled')+'.safetensors',type='flux2' if image else 'wan')
    vae=node(3,'VAELoader',vae_name=('flux2-vae' if image else 'wan_2.1_vae' if vace else 'wan2.2_vae')+'.safetensors')
    pos=node(4,'CLIPTextEncode',clip=clip,text=prompt)
    neg=node(5,'CLIPTextEncode',clip=clip,text='text, watermarks, blurry, deformed hands, distorted, artifacts, static frame, duplicate bodies')
    if reference:ref=node(6,'LoadImage',image='ref.png')
    if image:
        if reference:
            enc=node(7,'VAEEncode',pixels=ref,vae=vae)
            pos=node(8,'ReferenceLatent',conditioning=pos,latent=enc)
        latent=node(9,'EmptyFlux2LatentImage',width=w,height=h,batch_size=1)
        guider=node(10,'BasicGuider',model=model,conditioning=pos)
        schedule=node(11,'Flux2Scheduler',steps=steps,width=w,height=h)
        sampler=node(12,'KSamplerSelect',sampler_name='euler')
        noise=node(13,'RandomNoise',noise_seed=seed)
        samples=node(14,'SamplerCustomAdvanced',noise=noise,guider=guider,sampler=sampler,sigmas=schedule,latent_image=latent)
    else:
        model=node(7,'ModelSamplingSD3',model=model,shift=5.0)
        if vace:
            video=node(8,'GetVideoComponents',video=node(9,'LoadVideo',file='video.mp4'))
            masks=node(10,'GetVideoComponents',video=node(11,'LoadVideo',file='mask.mp4'))
            mask=node(12,'ImageToMask',image=masks,channel='red')
            pos=node(13,'WanVaceToVideo',width=w,height=h,length=n,batch_size=1,positive=pos,negative=neg,strength=1.0,vae=vae,control_video=video,control_masks=mask,**({'reference_image':ref} if reference else {}))
            neg=['13',1]
            latent=['13',2]
        else:
            latent=node(13,'Wan22ImageToVideoLatent',vae=vae,width=w,height=h,length=n,batch_size=1,**({'start_image':ref} if reference else {}))
        samples=node(14,'KSampler',model=model,seed=seed,steps=steps,cfg=5.5 if vace else 5.0,sampler_name='uni_pc',scheduler='simple',positive=pos,negative=neg,latent_image=latent,denoise=1.0)
        if vace:samples=node(15,'TrimVideoLatent',samples=samples,trim_amount=['13',3])
    decoded=node(16,'VAEDecodeTiled',samples=samples,vae=vae,tile_size=512,overlap=64,temporal_size=32,temporal_overlap=8)
    node(17,'SaveImage',images=decoded,filename_prefix='Filmverkstan')
    return g
if __name__=='__main__':
    for typ,ref in [('t2v',False),('i2v',True),('image',False),('image',True),('vace',True),('vace',False)]:
        out=build(typ,512,288,17,'A fairytale castle in the snow',2026,4 if typ=='image' else 20,ref)
        atomic(BASE/'workflows'/(typ+('-ref' if ref else '')+'.json'),out)
