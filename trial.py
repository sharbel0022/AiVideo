from compute import *
from graphs import build
from PIL import Image,ImageOps
D=H/'exports/demo'
coat='Animated fairytale illustration. The man wears a beautiful dark midnight blue double breasted wool coat, two neat rows of shiny silver round buttons, wide navy lapels. Dark blue jacket, gold key, consistent motion, cel shaded, illustrated storybook.'
castle='Beautiful hand-painted cinematic storybook illustration in the snowy mountains of Sweden. Majestic Nordic fairytale castle with many snow-covered pointed blue towers and glowing golden windows, distant alpine peaks and snow covered fir trees. Delicate snowflakes drift slowly across the scene, deep indigo winter twilight sky with luminous stars, slow smooth dolly forward, warm lights, magical, gouache, rich atmospheric depth, wide establishing shot.'
def ff(*args):subprocess.run([H/'tools/ffmpeg.exe','-hide_banner','-loglevel','error','-y',*map(str,args)],check=True)
def demo(kind='vace',n=33,w=512,h=288,ref=True,steps=20,start=4.5):
    m=Meter()
    try:
        g=build(kind,w,h,n,coat if kind=='vace' else castle,815,steps,ref)
        with Comfy() as c:
            if kind=='vace':
                for a,b in [('original','video'),('mask','mask')]:
                    ff('-ss',start,'-i',D/(a+'.mp4'),'-an','-vf',f'scale={w}:{h}','-frames:v',n,'-c:v','libx264','-crf','0','-pix_fmt','yuv420p',c.input/(b+'.mp4'))
            if ref:
                if kind=='i2v' and not (D/'castle.png').exists():
                    from demo_io import save
                    from demo_art import winter
                    save('castle.png',winter())
                img=D/('reference.png' if kind=='vace' else 'castle.png')
                ImageOps.fit(Image.open(img),(w,h)).save(c.input/'ref.png')
            print('Kör',c.log,flush=True)
            frames=c.execute(g)
            assert len(frames)==n
            path=D/({'t2v':'winter','i2v':'winter-i2v','vace':'vace-raw','image':'castle-ai' if not ref else 'castle-edited'}[kind])
            if kind=='image':shutil.copyfile(frames[0],path.with_suffix('.png'))
            else:ff('-framerate','24','-i',frames[0].parent/(frames[0].name.split('_')[0]+'_%05d_.png'),'-c:v','libx264','-crf',15,'-pix_fmt','yuv420p','-movflags','+faststart',path.with_suffix('.mp4'))
            for i in {0,n//2,n-1}:shutil.copyfile(frames[i],H/'reports'/f'{kind}-{i}.png')
            print(c.get('/system_stats')['devices'])
            stats=dict(**m.finish(),kind=kind,frames=n,width=w,height=h,reference=ref,steps=steps,start=start,file=path.name,torch=c.get('/system_stats')['devices'])
            atomic(H/'reports'/(path.name+'.json'),stats)
            print(stats)
    finally:m.finish()
if __name__=='__main__':demo()
