import type { Snapshot } from '../simulation/types'
import { MicroscopeScene } from './microscopeScene'
import { frameDue, nextFrameDeadline, QUALITY, type Quality } from './visualMath'

const host = document.querySelector<HTMLDivElement>('#scene')!
const button = document.querySelector<HTMLButtonElement>('#run')!
const result = document.querySelector<HTMLElement>('#result')!

async function measure(snapshot: Snapshot, quality: Quality) {
  const scene = new MicroscopeScene(host, quality)
  const w = host.clientWidth, h = host.clientHeight
  scene.resize(w, h, quality)
  const view = { x: snapshot.config.width / 2, y: snapshot.config.height / 2,
    scale: Math.max(snapshot.config.width / w, snapshot.config.height / h) * 1.12 }
  const layers = { quality, trails: false, senses: false, density: false }
  const intervals: number[] = []
  let start = 0, measured = 0, lastDraw = 0, deadline = 0, raf = 0, firstRaf = 0
  try {
    await new Promise<void>(resolve => {
      const frame = (now: number) => {
        if (!start) start = now
        if (now - start >= 500 && !measured) {
          measured = now; lastDraw = 0; deadline = 0; firstRaf = now
        }
        if (measured) raf++
        if (frameDue(now,deadline)) {
          if (measured && lastDraw >= measured) intervals.push(now - lastDraw)
          scene.draw(snapshot, snapshot.organisms, view, layers, null, w, h)
          lastDraw = now
          deadline = nextFrameDeadline(now,deadline,QUALITY[quality].fps)
        }
        if (measured && now - measured >= 5000) resolve()
        else requestAnimationFrame(frame)
      }
      requestAnimationFrame(frame)
    })
    const seconds = intervals.reduce((a, b) => a + b, 0) / 1000
    const sorted = [...intervals].sort((a, b) => a - b)
    return { quality, target_fps: QUALITY[quality].fps, renderer: scene.fallback ? 'Canvas 2D' : 'WebGL',
      width: w, height: h, device_pixel_ratio: window.devicePixelRatio,
      draw_fps: Number((intervals.length / seconds).toFixed(1)),
      raf_fps: Number((raf * 1000 / (performance.now() - firstRaf)).toFixed(1)),
      p95_draw_interval_ms: Number((sorted[Math.floor(sorted.length * .95)] ?? 0).toFixed(1)),
      measured_seconds: Number(seconds.toFixed(2)) }
  } finally { scene.dispose() }
}

button.addEventListener('click', async () => {
  button.disabled = true
  try {
    const response = await fetch('/api/world')
    if (!response.ok) throw new Error('Local backend unavailable')
    const snapshot = await response.json() as Snapshot
    const results = []
    for (const quality of Object.keys(QUALITY) as Quality[]) {
      result.textContent = 'Measuring ' + quality + '… Keep this tab visible.'
      results.push(await measure(snapshot, quality))
    }
    result.textContent = JSON.stringify({ status: 'complete', tick: snapshot.tick,
      population: snapshot.organisms.length, resources: snapshot.resources.length,
      conditions: 'Frozen snapshot, overlays off, 0.5 s warmup and 5 s per preset', results }, null, 2)
  } catch (error) { result.textContent = String(error) }
  finally { button.disabled = false }
})
