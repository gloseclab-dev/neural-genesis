import { useState } from 'react'
import type { Inspection } from '../simulation/types'
import { genomeVisual } from '../visualization/visualMath'

export type ArchivedOrganism = { id: number; parent: number | null; generation: number; birth_tick: number
  death_tick: number | null; genome: Record<string, number> }
export function CreaturePreview({ inspection }: { inspection: Inspection }) {
  const g=inspection.genome
  const visual=genomeVisual([g.speed,g.sensory_range,g.efficiency,g.metabolism,g.reproduction_threshold,...inspection.weights.slice(0,4)])
  const points=Array.from({length:48},(_,i) => {
    const a=i/48*Math.PI*2, r=1+.12*Math.cos(a*visual.symmetry+visual.shape)
    return [Math.cos(a)*52*r,Math.sin(a)*28*r]
  })
  const path=points.map(([x,y],i) => (i?'L':'M')+x.toFixed(1)+' '+y.toFixed(1)).join(' ')+' Z'
  const color='hsl('+visual.hue+' 78% 62%)'
  return <svg className="creature-preview" viewBox="-110 -58 220 116" role="img" aria-label="Genome encoded organism preview">
    <g transform="rotate(-12)">
      <ellipse rx="72" ry="39" fill={color} opacity=".08" />
      <path d="M-35 -14 Q-60 -20 -83 -34 Q-62 -8 -38 0 M-35 14 Q-60 20 -83 34 Q-62 8 -38 0" fill={color} opacity=".7" />
      <path d={path} fill={color} fillOpacity=".48" stroke={color} strokeWidth="1.5" />
      {Array.from({length:3},(_,i) => <ellipse key={i} cx={-20+i*17} cy="0" rx={3+visual.pattern*3} ry={9-i*2}
        fill="#bffff1" opacity={.35+i*.15} />)}
      <ellipse cx="12" cy="0" rx="11" ry="6" fill="#d9fff4" />
      <path d="M40 -10 Q61 -15 70 -26 M40 10 Q61 15 70 26" stroke={color} fill="none" strokeWidth="1.8" />
    </g>
  </svg>
}

export function BrainViewer({ inspection, close }: { inspection: Inspection; close: () => void }) {
  const names=[['Energy','Resource X','Resource Y','Distance','Density'],
    Array.from({length:8},(_,i) => 'Hidden '+(i+1)), ['Direction X','Direction Y','Intensity','Rest']]
  const values=[inspection.neural?.inputs,inspection.neural?.hidden,inspection.neural?.outputs]
  const xs=[110,350,590], ys=(layer:number,i:number) => 42+(i+1)*340/(names[layer].length+1)
  const edges: {x1:number;y1:number;x2:number;y2:number;weight:number}[]=[]
  for (let i=0;i<5;i++) for (let j=0;j<8;j++)
    edges.push({x1:xs[0],y1:ys(0,i),x2:xs[1],y2:ys(1,j),weight:inspection.weights[i*8+j]})
  for (let i=0;i<8;i++) for (let j=0;j<4;j++)
    edges.push({x1:xs[1],y1:ys(1,i),x2:xs[2],y2:ys(2,j),weight:inspection.weights[48+i*4+j]})
  return <div className="modal-backdrop" onClick={close}><section className="panel brain-modal" role="dialog" aria-modal="true"
    aria-label="Neural brain viewer" onClick={e => e.stopPropagation()}>
    <div className="scope-dialog-title"><div><small>NETWORK INSPECTION</small><h2>Neural brain · #{inspection.id}</h2></div>
      <button className="outline-button" onClick={close}>Close</button></div>
    <p>5 inputs · 8 hidden units · 4 outputs. Hover connections for weights.</p>
    <svg viewBox="0 0 700 400" className="brain-svg" role="img" aria-label="Neural network connections">
      {['Inputs','Hidden','Outputs'].map((n,i) => <text key={n} x={xs[i]} y="24" textAnchor="middle" fill="#8da8b5" fontSize="14">{n}</text>)}
      {edges.map((e,i) => <line key={i} {...e} stroke={e.weight>=0?'#50d8b8':'#aa86ff'}
        strokeOpacity={.12+Math.min(1,Math.abs(e.weight))*.55} strokeWidth={.6+Math.abs(e.weight)*1.2}>
        <title>Weight {e.weight.toFixed(4)}</title></line>)}
      {names.map((layer,l) => layer.map((name,i) => <g key={l+'-'+i}>
        <circle cx={xs[l]} cy={ys(l,i)} r="9" fill="#163d39" stroke="#75ead4" />
        <text x={xs[l]+14} y={ys(l,i)-3} fill="#e2f3f1" fontSize="12">{name}</text>
        <text x={xs[l]+14} y={ys(l,i)+11} fill="#8ea8b5" fontSize="10">{values[l]?.[i]?.toFixed(3) ?? 'No activation'}</text>
      </g>))}
    </svg>
    <p><span className="positive">● Positive</span> &nbsp; <span className="negative">● Negative</span> · Values from the last native decision when available.</p>
    {inspection.neural && <p>Applied outputs: {inspection.neural.applied_outputs.map(n => n.toFixed(3)).join(' · ')}</p>}
  </section></div>
}

export function OrganismInspector({ inspection, archived, onSelect }: { inspection: Inspection | null; archived: ArchivedOrganism | null; onSelect: (id: number | null) => void }) {
  const [brain,setBrain]=useState(false)
  return <section className="scope-inspector">
    <div className="scope-section-label">ORGANISM INSPECTOR</div>
    {!inspection && archived ? <><div className="inspect-id">Archived #{archived.id}<span>GEN {archived.generation}</span></div>
      <p>Born {archived.birth_tick} · Died {archived.death_tick ?? 'Unknown'}</p>
      {archived.parent !== null && <button onClick={() => onSelect(archived.parent)}>Parent #{archived.parent}</button>}
      <div className="trait-list">{Object.entries(archived.genome).map(([k,v]) =>
        <div key={k}><span>{k.replaceAll('_',' ')}</span><strong>{v.toFixed(2)}</strong></div>)}</div></>
      : !inspection ? <p>Select a creature in the microscope or use the organism list.</p> : <>
      <CreaturePreview inspection={inspection} />
      <div className="inspect-id">Organism #{inspection.id}<span>GEN {inspection.generation}</span></div>
      <div className="trait-list"><div><span>Energy</span><strong>{inspection.energy.toFixed(1)}</strong></div>
        <div><span>Born at tick</span><strong>{inspection.birth_tick ?? 'Unknown'}</strong></div>
        {Object.entries(inspection.genome).map(([k,v]) => <div key={k}><span>{k.replaceAll('_',' ')}</span><strong>{v.toFixed(2)}</strong></div>)}
        <div><span>Parent</span>{inspection.parent === null ? <strong>Founder</strong> :
          <button onClick={() => onSelect(inspection.parent)}>#{inspection.parent}</button>}</div>
      </div>
      {!!inspection.offspring.length && <div className="offspring">Offspring {inspection.offspring.map(id =>
        <button key={id} onClick={() => onSelect(id)}>#{id}</button>)}</div>}
      <button className="outline-button brain-button" onClick={() => setBrain(true)}>Open neural brain ↗</button>
      {brain && <BrainViewer inspection={inspection} close={() => setBrain(false)} />}
    </>}
  </section>
}
