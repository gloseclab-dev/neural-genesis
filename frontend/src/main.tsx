import React, { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Icon, Logo } from './components/Icons'
import { PopulationChart } from './components/PopulationChart'
import { CortexCenter } from './components/CortexCenter'
import { ScientistWorkspace } from './components/ScientistWorkspace'
import { OrganismInspector, type ArchivedOrganism } from './components/OrganismInspector'
import { request, type Config, type Inspection, type Snapshot } from './simulation/types'
import './style.css'

const WorldViewport = lazy(() => import('./visualization/WorldViewport').then(m => ({ default: m.WorldViewport })))

function App() {
  const [world, setWorld] = useState<Snapshot | null>(null)
  const [connected, setConnected] = useState(false)
  const [selected, setSelected] = useState<number | null>(null)
  const [inspection, setInspection] = useState<Inspection | null>(null)
  const [archived, setArchived] = useState<ArchivedOrganism | null>(null)
  const [history, setHistory] = useState<number[]>([])
  const [draft, setDraft] = useState<Config | null>(null)
  const [cortexOpen, setCortexOpen] = useState(false)
  const [scientistOpen, setScientistOpen] = useState(false)
  const [error, setError] = useState('')
  const lastTick = useRef(-1)
  useEffect(() => {
    let socket: WebSocket | null = null, timer: ReturnType<typeof setTimeout>, stopped = false
    function connect() {
      socket = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws')
      socket.onopen = () => setConnected(true)
      socket.onmessage = event => {
        const state = JSON.parse(event.data) as Snapshot
        setWorld(state)
        if (state.tick < lastTick.current) { setHistory([]); lastTick.current = -1; setSelected(null) }
        if (state.tick !== lastTick.current) {
          lastTick.current = state.tick
          setHistory(h => [...h.slice(-119), state.stats.population])
        }
      }
      socket.onclose = () => { setConnected(false); if (!stopped) timer = setTimeout(connect, 1500) }
      socket.onerror = () => socket?.close()
    }
    connect()
    return () => { stopped = true; clearTimeout(timer); socket?.close() }
  }, [])

  const inspectTick = world ? Math.floor(world.tick / 10) : 0
  const exists = selected !== null && !!world?.organisms.some(o => o.id === selected)
  useEffect(() => {
    let active = true
    if (!exists || selected === null) {
      setInspection(null)
      if (selected !== null) request<{records: ArchivedOrganism[]}>('scientist/lineage?identifier='+selected)
        .then(r => { if (active) setArchived(r.records.find(x => x.id===selected) ?? null) }).catch(() => {})
      return () => { active=false }
    }
    setArchived(null)
    request<Inspection>('organisms/' + selected).then(v => { if (active) setInspection(v) })
      .catch(() => { if (active) setInspection(null) })
    return () => { active = false }
  }, [selected, exists, inspectTick])

  async function command(path: string, body?: unknown, method = 'POST') {
    try {
      setError('')
      const result = await request<Snapshot | object>(path, method, body)
      if ('tick' in result) setWorld(result)
      if (path === 'reset' || path === 'config') {
        if ('tick' in result) {
          setHistory([result.stats.population]); lastTick.current = result.tick
        } else {
          setHistory([]); lastTick.current = -1
        }
        setSelected(null); setInspection(null)
      }
      if (path === 'config') setDraft(null)
    } catch (e) { setError(e instanceof Error ? e.message : 'Request failed') }
  }

  return <div className="app-shell">
    <header className="topbar">
      <div className="brand"><Logo /><div><strong>NEURAL GENESIS</strong><span>Artificial Life Engine</span></div></div>
      <div className="top-meta"><span className={'status-dot ' + (connected ? '' : 'offline')} />
        {connected ? 'Backend connected' : 'Connecting'} <span className="meta-divider" /> <span className="phase">ALPHA 0.1</span>
        <button className="outline-button" onClick={() => setScientistOpen(!scientistOpen)}>
          {scientistOpen ? 'Observation lab' : 'Scientist'}</button></div>
    </header>
    <main>
      {scientistOpen ? <ScientistWorkspace /> : <>
      <div className="page-heading">
        <div><div className="eyebrow"><span className="eyebrow-line" /> OBSERVATION LAB</div>
          <h1>Ecosystem microscope</h1><p>Live observation of a computational ecosystem.</p></div>
        <div className="cortex-actions"><button className="outline-button" onClick={() => setCortexOpen(true)}>
          <Icon name="dna" /> Cortex</button>
          <button className="outline-button" disabled={!world} onClick={() => world && setDraft({ ...world.config })}>
          <Icon name="settings" /> Configuration</button></div>
      </div>
      {error && <div className="error-banner" role="alert">{error}<button onClick={() => setError('')}>Dismiss</button></div>}
      {!world ? <div className="panel loading">Waiting for the local simulation server…</div> :
      <div className="dashboard">
        <section className="panel world-panel">
          <div className="panel-heading"><div className="heading-group"><span className="panel-icon"><Icon name="target" /></span>
            <div><h2>World viewport</h2><span className="subtle">Live spatial observation</span></div></div>
            <span className={'state-pill ' + (world.running ? 'active' : '')}><i />{world.running ? 'RUNNING' : 'PAUSED'}</span>
          </div>
          <Suspense fallback={<div className="microscope loading">Loading microscope…</div>}>
            <WorldViewport snapshot={world} selected={selected} onSelect={id => { setArchived(null); setSelected(id) }} />
          </Suspense>
          <div className="controls">
            <div className="control-buttons">
              <button className="primary-button" onClick={() => command(world.running ? 'pause' : 'start')}>
                <Icon name={world.running ? 'pause' : 'play'} />{world.running ? 'Pause' : 'Play'}</button>
              <button className="outline-button" disabled={world.running} onClick={() => command('step')} title="Advance one fixed timestep"><Icon name="step" /> Step</button>
              <button className="icon-button" onClick={() => command('reset')} title="Reset simulation" aria-label="Reset simulation"><Icon name="reset" /></button>
            </div>
            <label className="speed-control">Speed <select value={world.speed} onChange={e => command('speed', { speed: Number(e.target.value) })}>
              {[0.25, 0.5, 1, 2, 4].map(v => <option key={v} value={v}>{v}×</option>)}</select></label>
          </div>
          <div className="legend"><span><i className="organism-dot" />Organisms</span><span><i className="resource-dot" />Resources</span>
            <span className="world-time"><Icon name="clock" size={14} /> T+ {world.time.toFixed(1)} s · Tick {world.tick}</span></div>
          <details className="cohort-details">
            <summary>Generation measurements</summary>
            <p>Lifetime totals divided by observed organism-seconds. Compare cohorts with similar exposure.</p>
            <table><thead><tr><th>Generation</th><th>Organism s</th><th>Energy / s</th><th>Births / s</th></tr></thead>
              <tbody>{world.stats.cohorts.map(c => <tr key={c.generation}><td>{c.generation === 63 ? '63+' : c.generation}</td>
                <td>{c.organism_seconds.toFixed(1)}</td><td>{c.energy_per_second.toFixed(3)}</td><td>{c.births_per_second.toFixed(3)}</td></tr>)}</tbody>
            </table>
            {!world.stats.cohorts.length && <p>Advance the simulation to collect measurements.</p>}
          </details>
        </section>
        <aside className="sidebar">
          <section className="panel telemetry">
            <div className="section-title"><Icon name="activity" /><h2>World telemetry</h2></div>
            <div className="metrics">
              <Metric label="Population" value={world.stats.population} icon="users" tone="cyan" />
              <Metric label="Resources" value={world.stats.resources} icon="leaf" tone="green" />
              <Metric label="Max generation" value={world.stats.max_generation} icon="layers" tone="violet" />
              <Metric label="Mean energy" value={world.stats.mean_energy.toFixed(1)} icon="activity" tone="blue" />
            </div>
          </section>
          <section className="panel history-panel">
            <div className="section-title"><Icon name="activity" /><h2>Population history</h2></div>
            <PopulationChart values={history} /><div className="chart-caption">Recent snapshots <span>{history.length} samples</span></div>
          </section>
          <section className="scope-side">
            <label className="organism-picker">Organism
              <select value={selected ?? ''} onChange={e => setSelected(e.target.value ? Number(e.target.value) : null)}>
                <option value="">Select an organism</option>
                {selected !== null && !exists && <option value={selected}>#{selected} · Archived</option>}
                {world.organisms.map(o => <option key={o.id} value={o.id}>#{o.id} · Gen {o.generation}</option>)}
              </select>
            </label>
            <OrganismInspector key={selected} inspection={exists && inspection?.id===selected ? inspection : null}
              archived={!exists && archived?.id===selected ? archived : null}
              onSelect={id => { setArchived(null); setSelected(id) }} />
          </section>
        </aside>
      </div>}
      <footer><span>NEURAL GENESIS <b> / </b> OBSERVATION SYSTEM</span><span>{world ? 'SEED ' + world.config.seed + ' · ' + world.config.provider.toUpperCase() : 'LOCAL SESSION'}</span></footer>
      </>}
    </main>
    {cortexOpen && <CortexCenter close={() => setCortexOpen(false)} />}
    {draft && <div className="modal-backdrop" onClick={() => setDraft(null)}>
      <form className="panel modal" onClick={e => e.stopPropagation()} onSubmit={e => { e.preventDefault(); command('config', draft, 'PUT') }}>
        <div className="section-title"><Icon name="settings" /><h2>World configuration</h2></div>
        <p className="subtle">Applying settings resets the world and pauses the simulation.</p>
        {([
          ['seed', 'Random seed', 0, 4294967295, 1], ['width', 'World width', 200, 3000, 1],
          ['height', 'World height', 200, 3000, 1], ['initial_population', 'Initial population', 0, 500, 1],
          ['max_population', 'Population limit', 1, 500, 1], ['max_resources', 'Resource capacity', 0, 400, 1],
          ['mutation_rate', 'Mutation rate', 0, 1, 0.01],
        ] as const).map(([key, label, min, max, step]) => <label className="field" key={key}>{label}
          <input type="number" required min={min} max={max} step={step} value={draft[key]}
            onChange={e => setDraft({ ...draft, [key]: Number(e.target.value) })} /></label>)}
        <label className="field">Decision provider <select value={draft.provider} onChange={e => setDraft({ ...draft, provider: e.target.value as Config['provider'] })}>
          <option value="native">Native neural network</option><option value="mock">Deterministic mock</option></select></label>
        <div className="modal-actions"><button type="button" className="outline-button" onClick={() => setDraft(null)}>Cancel</button>
          <button className="primary-button" type="submit">Apply & reset</button></div>
      </form>
    </div>}
  </div>
}

function Metric({ label, value, icon, tone }: { label: string; value: string | number; icon: string; tone: string }) {
  return <div className={'metric ' + tone}><Icon name={icon} size={17} /><strong>{value}</strong><span>{label}</span></div>
}

createRoot(document.getElementById('root')!).render(<App />)
