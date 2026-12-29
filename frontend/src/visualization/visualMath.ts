import type { Organism, Snapshot } from '../simulation/types'

export type Quality = 'Low' | 'Balanced' | 'High'
export const QUALITY = {
  Low: { pixelRatio: 1, fps: 30, segments: 12, trail: 5 },
  Balanced: { pixelRatio: 1.25, fps: 45, segments: 20, trail: 10 },
  High: { pixelRatio: 1.75, fps: 60, segments: 32, trail: 16 },
} as const

// Preserve the target cadence across refresh boundaries, including 45 FPS on 60 Hz displays.
export function frameDue(now: number, deadline: number) {
  return deadline === 0 || now + .5 >= deadline
}
export function nextFrameDeadline(now: number, deadline: number, fps: number) {
  const interval = 1000 / fps
  return !deadline || now - deadline > interval * 2 ? now + interval : deadline + interval
}

const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v))
export function genomeVisual(values: number[]) {
  const [speed = 1.7, range = 60, efficiency = 1.25, metabolism = .8, threshold = 72,
    w0 = 0, w1 = 0, w2 = 0, w3 = 0] = values
  const norm = (v: number, lo: number, hi: number) => clamp((v - lo) / (hi - lo), 0, 1)
  const elongation = norm(speed, .4, 3)
  const sensory = norm(range, 15, 110)
  const symmetry = 3 + Math.round(norm(metabolism, .15, 1.5) * 3)
  const shape = Math.min(7, Math.floor(elongation * 4) * 2 + (symmetry % 2)) % 8
  const hue = 155 + norm(efficiency, .5, 2) * 105 + w0 * 9
  return { shape, hue, elongation, sensory, symmetry, pattern: norm(w1, -1, 1),
    appendage: .35 + sensory * .8, brightness: .65 + norm(threshold, 55, 90) * .3,
    tilt: w2 * .12, accent: norm(w3, -1, 1) }
}

// Only interpolate IDs present in the newest snapshot. A birth starts at its
// reported position and a death disappears immediately.
export function interpolate(previous: Snapshot | null, current: Snapshot, alpha: number): Organism[] {
  if (!previous || previous.tick >= current.tick ||
      previous.config.seed !== current.config.seed ||
      previous.config.width !== current.config.width || previous.config.height !== current.config.height)
    return current.organisms
  const before = new Map(previous.organisms.map(o => [o.id, o]))
  const t = clamp(alpha, 0, 1)
  return current.organisms.map(o => {
    const p = before.get(o.id)
    if (!p) return o
    const angle = Math.atan2(Math.sin(o.heading - p.heading), Math.cos(o.heading - p.heading))
    return { ...o, x: p.x + (o.x - p.x) * t, y: p.y + (o.y - p.y) * t, heading: p.heading + angle * t }
  })
}
