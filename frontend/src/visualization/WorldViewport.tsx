import { useEffect, useRef, useState } from 'react'
import type { Snapshot } from '../simulation/types'
import { request } from '../simulation/types'
import { MicroscopeScene, type Layers, type View } from './microscopeScene'
import { frameDue, interpolate, nextFrameDeadline, QUALITY, type Quality } from './visualMath'

type Props = { snapshot: Snapshot; selected: number | null; onSelect: (id: number | null) => void }

export function WorldViewport({ snapshot, selected, onSelect }: Props) {
  const host = useRef<HTMLDivElement>(null), frameHost = useRef<HTMLDivElement>(null)
  const [quality,setQuality] = useState<Quality>('Low')
  const [trails,setTrails] = useState(false), [senses,setSenses] = useState(false), [density,setDensity] = useState(false)
  const [tracking,setTracking] = useState(false), [cinema,setCinema] = useState(false)
  const [fps,setFps] = useState(0), [fallback,setFallback] = useState(false)
  const [notice,setNotice] = useState('')
  const state = useRef({ snapshot, selected, onSelect, quality, trails, senses, density, tracking, cinema })
  state.current = { snapshot, selected, onSelect, quality, trails, senses, density, tracking, cinema }
  const view = useRef<View>({x:snapshot.config.width/2,y:snapshot.config.height/2,scale:1})
  const target = useRef<View>({...view.current})
  const reset = useRef<() => void>(() => {})
  const width=snapshot.config.width, height=snapshot.config.height

  useEffect(() => {
    const el=host.current
    if (!el) return
    const scene=new MicroscopeScene(el,quality)
    setFallback(scene.fallback)
    let w=1,h=1, frame=0, previous: Snapshot | null=null, current=state.current.snapshot
    let received=performance.now(), deadline=0, frames=0, fpsStart=received
    const fit=() => {
      target.current={x:width/2,y:height/2,scale:Math.max(width/w,height/h)*1.12}
      view.current={...target.current}
    }
    reset.current=fit
    const resize=() => {
      w=Math.max(1,el.clientWidth); h=Math.max(1,el.clientHeight)
      scene.resize(w,h,quality); fit()
    }
    const observer=new ResizeObserver(resize); observer.observe(el); resize()
    let down: {x:number;y:number;view:View;moved:boolean} | null=null
    const canvas=el.querySelector('canvas')!
    const pointerDown=(e:PointerEvent) => {
      down={x:e.clientX,y:e.clientY,view:{...target.current},moved:false}
      canvas.setPointerCapture(e.pointerId)
    }
    const pointerMove=(e:PointerEvent) => {
      if (!down) return
      const dx=e.clientX-down.x,dy=e.clientY-down.y
      if (Math.hypot(dx,dy)>4) down.moved=true
      if (down.moved) {
        target.current.x=down.view.x-dx*down.view.scale
        target.current.y=down.view.y-dy*down.view.scale
      }
    }
    const pointerUp=(e:PointerEvent) => {
      if (down && !down.moved) {
        const r=canvas.getBoundingClientRect(), v=view.current
        const x=v.x+(e.clientX-r.left-w/2)*v.scale, y=v.y+(e.clientY-r.top-h/2)*v.scale
        let id:number|null=null, best=Math.max(12,v.scale*12)
        for (const o of state.current.snapshot.organisms) {
          const d=Math.hypot(o.x-x,o.y-y)
          if (d<best) { best=d; id=o.id }
        }
        state.current.onSelect(id)
      }
      down=null
    }
    const wheel=(e:WheelEvent) => {
      e.preventDefault()
      const r=canvas.getBoundingClientRect(), t=target.current
      const next=Math.max(Math.max(width/w,height/h)/8,Math.min(Math.max(width/w,height/h)*3,t.scale*Math.exp(e.deltaY*.0014)))
      const dx=e.clientX-r.left-w/2,dy=e.clientY-r.top-h/2
      t.x+=dx*(t.scale-next); t.y+=dy*(t.scale-next); t.scale=next
    }
    canvas.addEventListener('pointerdown',pointerDown); canvas.addEventListener('pointermove',pointerMove)
    canvas.addEventListener('pointerup',pointerUp); canvas.addEventListener('pointercancel',() => {down=null})
    canvas.addEventListener('wheel',wheel,{passive:false})
    const draw=(now:number) => {
      const s=state.current
      if (s.snapshot !== current) {
        if (s.snapshot.tick !== current.tick) { previous=current; received=now }
        current=s.snapshot
      }
      if (frameDue(now,deadline)) {
        if (s.tracking && s.selected !== null) {
          const o=current.organisms.find(o => o.id===s.selected)
          if (o) { target.current.x=o.x; target.current.y=o.y }
        }
        const v=view.current,t=target.current
        v.x+=(t.x-v.x)*.22; v.y+=(t.y-v.y)*.22; v.scale+=(t.scale-v.scale)*.22
        const alpha=current.running ? Math.min(1,(now-received)/(100/ current.speed)) : 1
        const organisms=interpolate(previous,current,alpha)
        const layers:Layers={quality,trails:s.trails,senses:s.senses,density:s.density}
        scene.draw(current,organisms,v,layers,s.selected,w,h)
        deadline=nextFrameDeadline(now,deadline,QUALITY[quality].fps); frames++
        if (now-fpsStart>=1000) { setFps(Math.round(frames*1000/(now-fpsStart))); frames=0; fpsStart=now }
      }
      frame=requestAnimationFrame(draw)
    }
    frame=requestAnimationFrame(draw)
    return () => { cancelAnimationFrame(frame); observer.disconnect(); scene.dispose() }
  },[width,height,quality])

  useEffect(() => {
    const change=() => setCinema(document.fullscreenElement === frameHost.current)
    document.addEventListener('fullscreenchange',change)
    return () => document.removeEventListener('fullscreenchange',change)
  },[])
  useEffect(() => {
    if (!cinema) return
    let active=true
    const update=() => request<{discoveries:{title:string;tick:number}[]}>('scientist').then(r => {
      if (active) { const d=r.discoveries.at(-1); setNotice(d ? d.title+' · T'+d.tick : '') }
    }).catch(() => {})
    update(); const timer=setInterval(update,5000)
    return () => {active=false;clearInterval(timer)}
  },[cinema])
  async function present() {
    if (document.fullscreenElement) { await document.exitFullscreen(); return }
    if (cinema) { setCinema(false); return }
    try { await frameHost.current?.requestFullscreen(); setCinema(true) }
    catch { setCinema(true) }
  }
  return <div ref={frameHost} className={'microscope '+(cinema ? 'cinema' : '')}>
    <div className="microscope-canvas" ref={host} />
    <div className="scope-top"><span className="scope-label"><i /> LIVE MICROSCOPE <b>/</b> 2D PLANE</span>
      <span className="scope-render">{fallback ? 'CANVAS 2D' : 'WEBGL'} · {fps} FPS</span></div>
    {cinema && <div className="cinema-hud"><div><small>NEURAL GENESIS</small><strong>Living ecosystem</strong></div>
      <div><small>POPULATION</small><strong>{snapshot.stats.population}</strong></div>
      <div><small>GENERATION</small><strong>{snapshot.stats.max_generation}</strong></div>
      {notice && <span>{notice}</span>}</div>}
    <div className="scope-tools">
      <button onClick={() => reset.current()} title="Frame world">Frame</button>
      <button disabled={selected === null} className={tracking ? 'on' : ''} onClick={() => setTracking(!tracking)}>Track</button>
      <button className={trails ? 'on' : ''} onClick={() => setTrails(!trails)}>Trails</button>
      <button className={senses ? 'on' : ''} onClick={() => setSenses(!senses)}>Sense</button>
      <button className={density ? 'on' : ''} onClick={() => setDensity(!density)}>Density</button>
      <select aria-label="Render quality" value={quality} onChange={e => setQuality(e.target.value as Quality)}>
        {Object.keys(QUALITY).map(q => <option key={q}>{q}</option>)}</select>
      <button className={cinema ? 'on' : ''} onClick={present}>{cinema ? 'Exit cinema' : 'Cinema ⛶'}</button>
    </div>
  </div>
}
