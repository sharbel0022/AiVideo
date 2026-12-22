import test from 'node:test'
import assert from 'node:assert/strict'
import {suggestions,layers,lockMissing,shotEdit,attach,missingRefs,blank,newShot,frameMasks,cut,ordered,sourceTime,lengthOf,captionsFile,fitSize,clock,findShot} from './domain.ts'
test('orientering och tidsposition',()=>{
  const doc=blank()
  assert.deepEqual(fitSize(doc,720),[1280,720])
  assert.deepEqual(fitSize({...doc,aspectRatio:'9:16'},1080),[1080,1920])
  assert.deepEqual(fitSize({...doc,aspectRatio:'1:1'},1080),[1080,1080])
  const s=newShot()
  assert.deepEqual(findShot({...doc,shots:[s,s]},4),{index:1,time:0})
  assert.equal(clock(75.16,25),'01:15:04')
})
test('mask vid delning, övergång mellan nyckelrutor, separat skyddslager',()=>{
  const box={frame:0,layer:'garment',type:'box',points:[[0,.1],[.3,.7]],radius:.01}
  const marks=[box,{...box,frame:50,points:[[.2,.1],[.5,.7]]},{...box,layer:'protect'}]
  assert.deepEqual(frameMasks(marks,25)[0].points[0],[.1,.1])
  assert.equal(frameMasks(marks,50).length,2)
  const s={...newShot(),masks:marks,edit:{speed:1,endSpeed:2}}
  const a=cut(s,0,1,25),b=cut(s,1,s.duration,25)
  assert.equal(lengthOf([a,b]),s.duration)
  assert.equal(b.sourceIn,sourceTime(s,1))
  assert.equal(sourceTime(a,1),b.sourceIn)
  assert.equal(sourceTime(b,b.duration),sourceTime(s,s.duration))
  assert.equal(b.masks[0].frame,0)
})
test('plats för saknade filer och återlänkning utan ändrat original',()=>{
  const p={...blank(),shots:[{...newShot(),sourceAssetId:'absent',referenceIds:['absent'],edit:{backgroundId:'absent'}}]}
  const a={id:'local',kind:'image'}
  assert.equal(missingRefs(p,[a]).length,1)
  const q=attach(p,'absent',a)
  assert.equal(missingRefs(q,[a]).length,0)
  assert.equal(q.shots[0].edit.backgroundId,'local')
  assert.equal(p.shots[0].edit.backgroundId,'absent')
})
test('omflyttning utan överskrivning',()=>{
  const a=[1,2,3]
  assert.deepEqual(ordered(a,2,0),[3,1,2])
  assert.deepEqual(a,[1,2,3])
})
test('SRT och VTT med två skriftsystem',()=>{
  const lines=[{text:'Åäö • الشتاء',start:.95,end:61.25}]
  assert.equal(captionsFile(lines,false),'1\n00:00:00,950 --> 00:01:01,250\nÅäö • الشتاء\n')
  assert.match(captionsFile(lines,true),/^WEBVTT\n\n1\n00:00:00.950/)
})

test('nio masklager, skydd och negativa klick',()=>{
  const shot={...newShot(),edit:{identityLock:true}}
  const box={frame:0,type:'box',points:[[.2,.3],[.4,.5]],radius:.02}
  assert.equal(Object.keys(layers).length,9)
  assert.equal(lockMissing(shot),true)
  for(const layer of Object.keys(layers)){
    const mask={...box,layer}
    assert.equal(lockMissing({...shot,masks:[mask]}),['person','garment','background'].includes(layer))
    assert.equal(lockMissing({...shot,masks:[{...mask,type:'negative'}]}),true)
    assert.equal(frameMasks([mask],10)[0].layer,layer)
  }
})
test('maskförslag respekterar källa, rörelse, klipp, lås och manuella markeringar',()=>{
  const hint={type:'box',layer:'face',points:[[.02,.04],[.12,.15]],radius:.02}
  const shot={...newShot(),sourceAssetId:'original',sourceIn:2,duration:1,masks:[{...hint,frame:0}]}
  const hints=[1.99,2,2.1,3].map(time=>({...hint,time}))
  hints.push({...hint,time:2,layer:'hands'},{...hint,time:2,layer:'hands',points:[[.25,.25],[.5,.5]]})
  const result=suggestions(shot,'original',30,hints)
  assert.equal(result.length,3)
  assert.deepEqual(result[0],{...hint,frame:3})
  assert.equal(result[1].frame,0)
  assert.equal(result[2].layer,'hands')
  assert.equal(shot.masks.length,1)
  assert.deepEqual(suggestions(shot,'different',30,hints),[])
  assert.deepEqual(suggestions({...shot,edit:{speed:1.2}},'original',30,hints),[])
  assert.deepEqual(suggestions({...shot,locked:true},'original',30,hints),[])
})
test('plaggreferenser och lager återlänkas och följer klippgränsen',()=>{
  const s=newShot()
  const changed={...s,...shotEdit(s,{overlays:[{assetId:'movie',x:0,y:0,width:.4,height:.4,opacity:1}],
    garmentGuides:[{assetId:'photo',frame:0},{assetId:'photo',frame:25}]})}
  assert.deepEqual(changed.referenceIds,['movie','photo'])
  const p={...blank(),shots:[changed]}
  assert.deepEqual(missingRefs(p,[]),[['movie','visual'],['photo','image']])
  const q=attach(attach(p,'movie',{id:'newMovie'}),'photo',{id:'newPhoto'})
  const cutShot=cut(q.shots[0],1,2,25)
  assert.equal(cutShot.edit.overlays[0].assetId,'newMovie')
  assert.deepEqual(cutShot.edit.garmentGuides,[{assetId:'newPhoto',frame:0}])
  assert.equal(changed.edit.garmentGuides.length,2)
  assert.deepEqual(s.referenceIds,[])
})
