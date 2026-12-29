import test from 'node:test'
import assert from 'node:assert/strict'
import { frameDue, nextFrameDeadline, genomeVisual, interpolate, QUALITY } from '../.test-build/visualization/visualMath.js'

test('genome mapping is deterministic and bounded', () => {
  const genome=[2,70,1.5,.8,70,.2,-.4,.3,.1]
  assert.deepEqual(genomeVisual(genome),genomeVisual(genome))
  assert.notDeepEqual(genomeVisual(genome),genomeVisual([.5,20,.6,.2,60,0,0,0,0]))
  assert.ok(genomeVisual(genome).shape>=0 && genomeVisual(genome).shape<8)
})
test('interpolation respects identities, resets and angle wrapping', () => {
  const config={seed:1,width:100,height:100}
  const o={id:1,x:0,y:0,heading:3,visual:[]}
  const before={tick:1,config,organisms:[o,{...o,id:2}]}
  const after={tick:2,config,organisms:[{...o,x:10,heading:-3},{...o,id:3,x:20}]}
  const result=interpolate(before,after,.5)
  assert.equal(result[0].x,5); assert.ok(Math.abs(result[0].heading-Math.PI)<.01)
  assert.equal(result[1].x,20); assert.deepEqual(result.map(o=>o.id),[1,3])
  assert.equal(interpolate(after,before,.5),before.organisms)
})
test('quality limits are ordered and bounded', () => {
  assert.ok(QUALITY.Low.pixelRatio<=QUALITY.Balanced.pixelRatio)
  assert.ok(QUALITY.High.pixelRatio<=2 && QUALITY.High.trail<=16)
})

test('same-tick updates use the latest render state without ghost organisms', () => {
  const config={seed:42,width:1400,height:700}
  const previous={tick:8,config,organisms:[{id:1,x:10,y:20,heading:0}]}
  const current={tick:8,config,organisms:[{id:2,x:30,y:40,heading:1}]}
  assert.equal(interpolate(previous,current,.25),current.organisms)
  assert.deepEqual(interpolate(previous,current,.25).map(o=>o.id),[2])
})

test('frame pacing reaches the balanced target on a 60 Hz display', () => {
  let deadline=0, draws=0
  for (let i=1;i<=600;i++) {
    const now=i*1000/60
    if (frameDue(now,deadline)) { draws++; deadline=nextFrameDeadline(now,deadline,45) }
  }
  assert.ok(Math.abs(draws-450)<=1)
  assert.ok(nextFrameDeadline(10000,100,45)>10000)
})
