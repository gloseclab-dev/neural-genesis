import * as THREE from 'three'
import type { Organism, Snapshot } from '../simulation/types'
import { genomeVisual, QUALITY, type Quality } from './visualMath'

export type View = { x: number; y: number; scale: number }
export type Layers = { trails: boolean; senses: boolean; density: boolean; quality: Quality }
type Point = { x: number; y: number }

function shapeGeometry(variant: number, segments: number) {
  const vertices: number[] = [], colors: number[] = []
  const tri = (a: number[], b: number[], c: number[], shades: number[]) => {
    for (const p of [a,b,c]) vertices.push(p[0], p[1], 0)
    for (const s of shades) colors.push(s, s, s)
  }
  const symmetry = 3 + variant % 4
  const edge = (i: number) => {
    const a = i / segments * Math.PI * 2
    const r = 1 + .12 * Math.cos(a * symmetry + variant)
    return [Math.cos(a) * r, Math.sin(a) * r * (.48 + (variant % 3) * .06)]
  }
  for (let i=0; i<segments; i++) tri([.15,0], edge(i), edge(i+1), [1, .32, .32])
  for (const side of [-1,1]) {
    const tip = [-1.65 - (variant % 3) * .14, side * (.34 + variant * .035)]
    tri([-.65, side*.08], [-.52, side*.27], tip, [.65,.45,.15])
    tri([-.7, side*.08], tip, [-1.12, side*.12], [.65,.15,.3])
  }
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.Float32BufferAttribute(vertices, 3))
  g.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3))
  return g
}

export class MicroscopeScene {
  private renderer: THREE.WebGLRenderer | null = null
  private scene = new THREE.Scene()
  private camera = new THREE.OrthographicCamera()
  private groups: THREE.InstancedMesh[] = []
  private halo!: THREE.InstancedMesh
  private core!: THREE.InstancedMesh
  private rings!: THREE.InstancedMesh
  private food!: THREE.InstancedMesh
  private density!: THREE.InstancedMesh
  private trail!: THREE.LineSegments
  private dummy = new THREE.Object3D()
  private resources: { dispose: () => void }[] = []
  private histories = new Map<number, Point[]>()
  private lastTick = -1
  private lastSeed = -1
  private quality: Quality = 'Low'
  private ctx: CanvasRenderingContext2D | null = null
  private canvas: HTMLCanvasElement
  constructor(private host: HTMLElement, quality: Quality) {
    this.canvas = document.createElement('canvas')
    this.quality = quality
    try {
      this.renderer = new THREE.WebGLRenderer({ alpha: true, antialias: quality !== 'Low', powerPreference: 'low-power' })
      this.canvas = this.renderer.domElement
      this.setup()
    } catch {
      this.renderer?.dispose(); this.renderer = null
      this.canvas = document.createElement('canvas')
      this.ctx = this.canvas.getContext('2d')
    }
    host.appendChild(this.canvas)
  }
  get fallback() { return !this.renderer }
  private own<T extends { dispose: () => void }>(v: T): T { this.resources.push(v); return v }
  private setup() {
    const circle = this.own(new THREE.CircleGeometry(1, QUALITY[this.quality].segments))
    const body = this.own(new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide }))
    const plain = this.own(new THREE.MeshBasicMaterial({ color: 0xffffff }))
    const glow = this.own(new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: .12, depthWrite: false }))
    const ring = this.own(new THREE.RingGeometry(.96, 1, 64))
    const ringMat = this.own(new THREE.MeshBasicMaterial({ color: '#87e9dd', transparent: true, opacity: .55, depthWrite: false }))
    for (let i=0; i<8; i++) {
      const mesh = new THREE.InstancedMesh(this.own(shapeGeometry(i, QUALITY[this.quality].segments)), body, 500)
      mesh.frustumCulled = false; this.groups.push(mesh); this.scene.add(mesh)
    }
    this.halo = new THREE.InstancedMesh(circle, glow, 500)
    this.core = new THREE.InstancedMesh(circle, plain, 500)
    this.rings = new THREE.InstancedMesh(ring, ringMat, 2)
    this.food = new THREE.InstancedMesh(circle, plain, 400)
    this.density = new THREE.InstancedMesh(this.own(new THREE.PlaneGeometry(1,1)),
      this.own(new THREE.MeshBasicMaterial({ transparent: true, opacity: .22, depthWrite: false })), 192)
    const trailGeo = this.own(new THREE.BufferGeometry())
    trailGeo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(500 * 16 * 6), 3))
    this.trail = new THREE.LineSegments(trailGeo, this.own(new THREE.LineBasicMaterial({ color: '#59b9af', transparent: true, opacity: .35 })))
    for (const m of [this.halo,this.core,this.rings,this.food,this.density,this.trail]) {
      m.frustumCulled = false; this.scene.add(m)
    }
    this.trail.frustumCulled = false
  }
  private place(mesh: THREE.InstancedMesh, i: number, x: number, y: number, z: number, sx: number, sy: number, angle=0) {
    this.dummy.position.set(x, -y, z); this.dummy.scale.set(sx, sy, 1); this.dummy.rotation.z = -angle
    this.dummy.updateMatrix(); mesh.setMatrixAt(i, this.dummy.matrix)
  }
  private color(hue: number, brightness=1) {
    return new THREE.Color().setHSL(((hue % 360) + 360) % 360 / 360, .78, .57 * brightness)
  }
  resize(w: number, h: number, quality: Quality) {
    const ratio = Math.min(window.devicePixelRatio || 1, QUALITY[quality].pixelRatio)
    if (this.renderer) { this.renderer.setPixelRatio(ratio); this.renderer.setSize(w,h) }
    else { this.canvas.width = w * ratio; this.canvas.height = h * ratio; this.canvas.style.width = w+'px'; this.canvas.style.height = h+'px' }
  }
  draw(snapshot: Snapshot, organisms: Organism[], view: View, layers: Layers, selected: number | null, w: number, h: number) {
    if (snapshot.tick < this.lastTick || snapshot.config.seed !== this.lastSeed) this.histories.clear()
    if (snapshot.tick !== this.lastTick) {
      const alive = new Set(snapshot.organisms.map(o => o.id))
      for (const id of this.histories.keys()) if (!alive.has(id)) this.histories.delete(id)
      for (const o of snapshot.organisms) {
        const points = this.histories.get(o.id) ?? []
        points.push({x:o.x,y:o.y}); if (points.length > QUALITY[layers.quality].trail + 1) points.shift()
        this.histories.set(o.id,points)
      }
      this.lastTick = snapshot.tick; this.lastSeed = snapshot.config.seed
    }
    if (!this.renderer) { this.drawFallback(snapshot, organisms, view, layers, selected, w, h); return }
    const camera = this.camera
    camera.left=-w*view.scale/2; camera.right=w*view.scale/2
    camera.top=h*view.scale/2; camera.bottom=-h*view.scale/2
    camera.position.set(view.x,-view.y,20); camera.near=.1; camera.far=100; camera.updateProjectionMatrix()
    const counts = Array(8).fill(0) as number[]
    let ringCount=0
    organisms.forEach((o,i) => {
      const v = genomeVisual(o.visual), size=10 + v.elongation * 4
      const sx=size*(.8+v.elongation*.45), sy=size*(.8+v.sensory*.2)
      const color=this.color(v.hue,v.brightness), group=this.groups[v.shape], n=counts[v.shape]++
      this.place(group,n,o.x,o.y,2,sx,sy,o.heading)
      group.setColorAt(n,color)
      this.place(this.halo,i,o.x,o.y,1,sx*2.1,sy*1.25,o.heading); this.halo.setColorAt(i,color)
      this.place(this.core,i,o.x+Math.cos(o.heading)*sx*.12,o.y+Math.sin(o.heading)*sx*.12,3,
        sx*(.19+v.pattern*.10),sy*.17,o.heading)
      this.core.setColorAt(i,new THREE.Color('#d4fff1'))
      if (o.id === selected) {
        this.place(this.rings,ringCount++,o.x,o.y,4,size+7,size+7)
        if (layers.senses) this.place(this.rings,ringCount++,o.x,o.y,4,o.visual[1],o.visual[1])
      }
    })
    this.groups.forEach((m,i) => { m.count=counts[i] })
    this.halo.count=this.core.count=organisms.length; this.rings.count=ringCount
    this.food.count=snapshot.resources.length
    snapshot.resources.forEach(([x,y],i) => { this.place(this.food,i,x,y,1,2.3,2.3); this.food.setColorAt(i,this.color(148,.85)) })
    const bins = Array(192).fill(0) as number[]
    if (layers.density) for (const o of organisms) {
      const x=Math.min(15,Math.max(0,Math.floor(o.x/snapshot.config.width*16)))
      const y=Math.min(11,Math.max(0,Math.floor(o.y/snapshot.config.height*12))); bins[y*16+x]++
    }
    this.density.count=layers.density ? 192 : 0
    if (layers.density) bins.forEach((n,i) => {
      const bw=snapshot.config.width/16, bh=snapshot.config.height/12
      this.place(this.density,i,(i%16+.5)*bw,(Math.floor(i/16)+.5)*bh,0,bw,bh)
      this.density.setColorAt(i,this.color(185-Math.min(8,n)*9,Math.min(1,n/5)))
    })
    const attr = this.trail.geometry.getAttribute('position') as THREE.BufferAttribute
    let n=0
    if (layers.trails) for (const points of this.histories.values()) for (let i=1;i<points.length;i++) {
      if (n >= attr.count-1) break
      attr.setXYZ(n++,points[i-1].x,-points[i-1].y,1); attr.setXYZ(n++,points[i].x,-points[i].y,1)
    }
    this.trail.geometry.setDrawRange(0,n); attr.needsUpdate=true
    for (const m of [...this.groups,this.halo,this.core,this.rings,this.food,this.density]) {
      m.instanceMatrix.needsUpdate=true; if (m.instanceColor) m.instanceColor.needsUpdate=true
    }
    this.renderer.render(this.scene,camera)
  }
  private drawFallback(s: Snapshot, organisms: Organism[], v: View, l: Layers, selected: number | null, w: number, h: number) {
    const c=this.ctx; if (!c) return
    const ratio=this.canvas.width/w
    c.setTransform(ratio,0,0,ratio,0,0); c.clearRect(0,0,w,h)
    c.translate(w/2-v.x/v.scale,h/2-v.y/v.scale); c.scale(1/v.scale,1/v.scale)
    c.fillStyle='#70cfa2'
    for (const [x,y] of s.resources) { c.beginPath(); c.arc(x,y,2,0,Math.PI*2); c.fill() }
    for (const o of organisms) {
      const g=genomeVisual(o.visual), size=10+g.elongation*4
      if (l.trails) {
        const points=this.histories.get(o.id) ?? []
        c.strokeStyle='#397d76'; c.beginPath()
        points.forEach((p,i) => i ? c.lineTo(p.x,p.y) : c.moveTo(p.x,p.y)); c.stroke()
      }
      if (o.id===selected) {
        c.strokeStyle='#8ff5df'; c.beginPath(); c.arc(o.x,o.y,size+7,0,Math.PI*2); c.stroke()
        if (l.senses) { c.beginPath(); c.arc(o.x,o.y,o.visual[1],0,Math.PI*2); c.stroke() }
      }
      c.save(); c.translate(o.x,o.y); c.rotate(o.heading)
      c.fillStyle='hsla('+g.hue+',78%,57%,.12)'; c.beginPath(); c.ellipse(0,0,size*2,size,0,0,Math.PI*2); c.fill()
      c.fillStyle='hsl('+g.hue+',78%,57%)'; c.beginPath()
      for (let i=0;i<=12;i++) {
        const a=i/12*Math.PI*2, r=1+.12*Math.cos(a*g.symmetry)
        const x=Math.cos(a)*size*r, y=Math.sin(a)*size*.55*r
        if (!i) c.moveTo(x,y); else c.lineTo(x,y)
      }
      c.fill(); c.beginPath(); c.moveTo(-size*.6,-size*.2); c.lineTo(-size*(1+g.appendage),0); c.lineTo(-size*.6,size*.2); c.fill()
      c.fillStyle='#d4fff1'; c.beginPath(); c.ellipse(0,0,size*.22,size*.15,0,0,Math.PI*2); c.fill(); c.restore()
    }
    c.setTransform(ratio,0,0,ratio,0,0)
  }
  dispose() {
    for (const r of this.resources) r.dispose()
    this.scene.traverse(o => { if (o instanceof THREE.InstancedMesh) o.dispose() })
    this.renderer?.dispose(); this.canvas.remove(); this.histories.clear()
  }
}
