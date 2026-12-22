from trial import *
def verify(coat_only=False):
    from launch import offline
    os.environ['FILMSTUDIO_HOME']=str(H)
    offline()
    ff('-ss',5,'-i',D/'original.mp4','-frames:v',1,D/'sweater.png')
    for key,prompt,ref in [
        ('castle-ai',castle,None),
        ('castle-edited','Change the sky to rose gold sunset with soft pastel pink clouds, keep the same castle, mountains and snowy landscape.',D/'castle-ai.png'),
        ('coat-ai','Replace only the red sweater with a tailored dark navy-blue double-breasted wool winter coat with wide folded lapels and two neat rows of round shiny silver buttons. Keep the exact same man, position, hair, key, hand, pose and background unchanged. Keep flat vector illustration style.',D/'sweater.png')]:
        if coat_only and key!='coat-ai':continue
        meter=Meter()
        try:
            with Comfy() as c:
                if ref:ImageOps.fit(Image.open(ref),(768,432)).resize((768,448)).save(c.input/'ref.png')
                g=build('image',768,448,1,prompt,220,4,bool(ref))
                results=c.execute(g)
                assert len(results)==1
                img=Image.open(results[0]).convert('RGB')
                assert max(img.convert('L').getextrema())>30
                img.resize((768,432)).save(D/(key+'.png'))
                stats=dict(**meter.finish(),width=768,height=448,seed=220,ref=ref.name if ref else None,torch=c.get('/system_stats')['devices'])
                atomic(H/'reports'/(key+'.json'),stats)
                print(key,stats,flush=True)
        finally:meter.finish()
if __name__=='__main__':verify()
