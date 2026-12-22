from packages import *
import requests,copy
import cv2,numpy as np
def prove():
    client=requests.Session();client.trust_env=False
    url="http://127.0.0.1:"+str(read(H/'runtime/instance.json',{})['port'])
    state=client.get(url+'/api/state',timeout=15).json()
    token=state['token']
    doc=read(H/'exports/demo/project.json',{})
    original=doc['shots'][1]
    shot=copy.deepcopy(original)
    shot.update(sourceAssetId='demoOriginal',sourceIn=5.,duration=1.25,edit=dict(feather=2,margin=4))
    shot['masks']=[dict(m,frame=m['frame']-48) for m in shot['masks'] if 48<=m['frame']<78]
    sample=dict(shot,masks=[dict(type='box',points=[[.16,.04],[.7,.99]],frame=8,layer='person',radius=.01),dict(type='positive',points=[[.36,.78]],frame=8,layer='garment',radius=.01),dict(type='negative',points=[[.4,.32]],frame=8,layer='garment',radius=.01)])
    jobs=[('sam',{'shot':sample,'fps':24,'from':0,'to':16}),('vace',dict(shot=shot,fps=24,seed=592,prompt='Navy blue wool tailored coat with broad lapels and bright silver buttons, 2D storybook animation, keep the same pose and key.',referenceId='demoAIReference'))]
    evidence={}
    out=H/'reports/gpu-edit'
    out.mkdir(exist_ok=True)
    for kind,params in jobs:
        r=client.post(url+'/api/jobs',json={'kind':kind,'params':params},headers={'X-Session':token},timeout=30)
        if not r.ok:raise ValueError(r.text[:200])
        jid=r.json()['id']
        for _ in range(500):
            job=client.get(url+'/api/jobs/'+jid,timeout=10).json()
            if job['status'] in ['failed','cancelled','done']:break
            time.sleep(2)
        print(kind,job['status'],job['message'],flush=True)
        if job['status']!='done':continue
        result=job['result']
        evidence[kind]=result['metrics']
        if kind=='sam':
            assert len({m['frame'] for m in result['masks']})==17
            evidence[kind]['count']=len(result['masks'])
        else:
            dest=out/'plagg.mp4'
            dest.write_bytes(client.get(url+'/api/assets/'+result['assetId']+'/download',timeout=60).content)
            cap=cv2.VideoCapture(str(dest))
            images=[]
            while True:
                ret,im=cap.read()
                if not ret:break
                images.append(im)
            cap.release()
            assert len(images)==30
            cv2.imwrite(str(out/'contact.png'),np.vstack([np.hstack([images[i],images[j]]) for i,j in [(0,7),(13,15),(17,29)]]))
        atomic(out/'metrics.json',dict(metrics=evidence.get('vace',{}),sam=evidence.get('sam',{})))
    assert len(evidence)==2
if __name__=='__main__':prove()
