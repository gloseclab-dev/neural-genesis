import { useEffect, useState } from 'react'
import { request } from '../simulation/types'
import { Icon } from './Icons'

type Sample = { tick: number; population: number; resources: number; births: number; deaths: number
  consumed_resources: number; diversity: { mean_distance: number | null; sample_size: number }; energy: { mean: number | null } }
type Discovery = { title: string; tick: number; timestamp: string; window: number[]; sample_size: number
  measurements: object; limitations: string; classification: string }
type Research = { samples: Sample[]; discoveries: Discovery[]; cortex_events: { tick: number; accepted: boolean; reason: string }[] }
type Lineage = { id: number; parent: number | null; generation: number; birth_tick: number; death_tick: number | null
  genome: Record<string, number>; mutation_differences: Record<string, number> | null; weight_mutations: number | null }
type Arm = { population: number; resources: number; mutation_rate: number; intelligence: 'native' | 'mock' }
type Spec = { objective: string; hypothesis: string; seeds: number[]; ticks: number; baseline: Arm; experimental: Arm }
type Job = { id: string; status: string; progress: number; spec: Spec
  comparison: Record<string, { pairs: number; mean_difference: number | null; standard_error: number | null }> | null }
const defaultArm: Arm = { population: 60, resources: 100, mutation_rate: .08, intelligence: 'native' }
const initial: Spec = { objective: 'Compare mutation rates', hypothesis: 'Mutation rate may affect diversity.',
  seeds: [42, 43, 44], ticks: 100, baseline: { ...defaultArm }, experimental: { ...defaultArm, mutation_rate: .15 } }

function Series({ samples, metric }: { samples: Sample[]; metric: 'population' | 'diversity' }) {
  const values = samples.map(s => metric === 'population' ? s.population : s.diversity.mean_distance)
    .filter((v): v is number => v !== null)
  const max = Math.max(0.0001, ...values)
  const points = values.map((v, i) => (8 + 284 * i / Math.max(1, values.length - 1)) + ',' + (92 - v / max * 76)).join(' ')
  return <svg className="research-chart" viewBox="0 0 300 100" role="img" aria-label={metric + ' history'}>
    {[16, 40, 66, 92].map(y => <line key={y} x1="8" x2="292" y1={y} y2={y} stroke="#294052" strokeDasharray="3 4" />)}
    <polyline points={points} fill="none" stroke="#55e5cf" strokeWidth="2" />
  </svg>
}

function Measurements({ value }: { value: object }) {
  const entries = Object.entries(value) as [string, unknown][]
  const format = (v: unknown): string => typeof v === 'number'
    ? Number.isInteger(v) ? String(v) : String(Number(v.toPrecision(4)))
    : typeof v === 'object' && v !== null ? Array.isArray(v) ? `${v.length} entries`
      : Object.entries(v).map(([k, n]) => `${k.replaceAll('_', ' ')} ${format(n)}`).join(' · ') : String(v)
  return <div className="discovery-measurements">{entries.map(([key, v]) =>
    <div key={key}><span>{key.replaceAll('_', ' ')}</span><strong>{Array.isArray(v) && key === 'clusters'
      ? v.slice(0, 5).map(c => `#${c.representative} · ${c.size}`).join('  /  ') + (v.length > 5 ? `  +${v.length - 5}` : '')
      : format(v)}</strong></div>)}
    <details><summary>Recorded measurements</summary><pre>{JSON.stringify(value, null, 2)}</pre></details>
  </div>
}

export function ScientistWorkspace() {
  const [tab, setTab] = useState<'overview' | 'lineage' | 'experiments' | 'reports' | 'storage'>('overview')
  const [deleteConfirm, setDeleteConfirm] = useState(false)
  const [stored, setStored] = useState<Record<string, unknown[]> | null>(null)
  const [research, setResearch] = useState<Research | null>(null)
  const [records, setRecords] = useState<Lineage[]>([])
  const [focus, setFocus] = useState<number | null>(null)
  const [jobs, setJobs] = useState<Job[]>([])
  const [suggestions, setSuggestions] = useState<{ evidence: { tick: number }; spec: Spec }[]>([])
  const [spec, setSpec] = useState<Spec>(initial)
  const [seedText, setSeedText] = useState('42, 43, 44')
  const [reportId, setReportId] = useState('')
  const [report, setReport] = useState<Record<string, unknown> | null>(null)
  const [message, setMessage] = useState('')
  const [feedLimit, setFeedLimit] = useState(20)
  useEffect(() => {
    let active = true
    const refresh = () => {
      request<Research>('scientist').then(v => { if (active) setResearch(v) }).catch(() => {})
      request<Job[]>('experiments').then(v => { if (active) setJobs(v) }).catch(() => {})
      request<{ evidence: { tick: number }; spec: Spec }[]>('scientist/suggestions')
        .then(v => { if (active) setSuggestions(v) }).catch(() => {})
    }
    refresh(); const timer = setInterval(refresh, 3000)
    return () => { active = false; clearInterval(timer) }
  }, [])
  useEffect(() => {
    let active = true
    request<{ records: Lineage[] }>('scientist/lineage' + (focus === null ? '' : '?identifier=' + focus))
      .then(v => { if (active) setRecords(v.records) }).catch(() => {})
    return () => { active = false }
  }, [focus, tab, research?.samples.at(-1)?.tick])
  useEffect(() => {
    if (tab === 'storage') request<Record<string, unknown[]>>('research/storage').then(setStored).catch(() => setMessage('Storage unavailable.'))
  }, [tab])
  async function clearStorage() {
    try {
      const response = await fetch('/api/research/storage', {method:'DELETE', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({approved:true})})
      if (!response.ok) throw new Error()
      setDeleteConfirm(false); setStored(await request<Record<string, unknown[]>>('research/storage'))
      setMessage('Stored records deleted. New observations will continue to be saved.')
    } catch { setMessage('Unable to delete stored records.') }
  }
  async function act(path: string, body?: unknown) {
    try {
      setMessage('')
      await request(path, 'POST', body)
      setJobs(await request<Job[]>('experiments'))
      setMessage('Action completed.')
    } catch { setMessage('Action failed. Check the configuration and job status.') }
  }
  async function propose() {
    const seeds = seedText.split(',').map(s => Number(s.trim()))
    if (!seeds.length || seeds.some(n => !Number.isInteger(n) || n < 0 || n > 4294967295)) {
      setMessage('Enter up to three unsigned integer seeds.'); return
    }
    await act('experiments', { ...spec, seeds })
  }
  async function loadReport(id: string) {
    try { setReport(await request<Record<string, unknown>>('experiments/' + id + '/report')); setReportId(id); setMessage('') }
    catch { setMessage('Report unavailable.') }
  }
  async function interpret() {
    try {
      const result = await request<{ source: string; text: string }>('experiments/' + reportId + '/interpret', 'POST')
      setReport(r => r ? { ...r, ai_interpretation: result } : r)
    } catch { setMessage('Configure a Cortex provider first. Interpretation failed or budget was exhausted.') }
  }
  const selected = records.find(r => r.id === focus)
  const first = research?.samples.at(-12) ?? research?.samples[0]
  const last = research?.samples.at(-1)
  const seconds = first && last ? (last.tick - first.tick) * .1 : 0
  return <section className="scientist">
    <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-line" /> RESEARCH WORKSPACE</div>
      <h1>The Scientist</h1><p>Read-only observations and isolated evolutionary experiments.</p></div></div>
    <nav className="research-nav">{(['overview', 'lineage', 'experiments', 'reports', 'storage'] as const).map(t =>
      <button key={t} className={tab === t ? 'selected-tab' : 'outline-button'} onClick={() => setTab(t)}>{t}</button>)}</nav>
    {message && <p role="status" className="cortex-message">{message}</p>}
    {tab === 'overview' && <div className="research-grid">
      <section className="panel research-card"><div className="section-title"><Icon name="activity" /><h2>Research overview</h2></div>
        <p>Simulation measurements · {research?.samples.length ?? 0} samples</p>
        <div className="metric"><strong>{research?.samples.at(-1)?.population ?? '—'}</strong><span>Observed population</span></div>
        {first && last && <p>Mean energy {last.energy.mean?.toFixed(1) ?? '—'} · Resources {last.resources}<br />
          Births/s {seconds ? ((last.births - first.births) / seconds).toFixed(2) : '—'} ·
          Deaths/s {seconds ? ((last.deaths - first.deaths) / seconds).toFixed(2) : '—'}<br />
          Resources consumed in window {last.consumed_resources - first.consumed_resources}</p>}
        <h3>Population history</h3><Series samples={research?.samples ?? []} metric="population" />
        <h3>Genome diversity</h3><Series samples={research?.samples ?? []} metric="diversity" />
        <p>Mean normalized genome distance · sample of {research?.samples.at(-1)?.diversity.sample_size ?? 0}</p>
      </section>
      <section className="panel research-card"><div className="section-title"><Icon name="target" /><h2>Discovery feed</h2></div>
        {!research?.discoveries.length && <p>Advance the simulation to collect observations.</p>}
        {[...(research?.discoveries ?? [])].reverse().slice(0, feedLimit).map((d, i) => <article className="discovery" key={i}>
          <small>{d.classification} · Tick {d.tick} · {d.timestamp}</small><h3>{d.title}</h3>
          <p>Window {d.window.join('–')} · {d.sample_size} samples</p>
          <Measurements value={d.measurements} /><p>{d.limitations}</p></article>)}
        {(research?.discoveries.length ?? 0) > feedLimit && <button className="outline-button" onClick={() => setFeedLimit(n => n + 20)}>Show more discoveries</button>}
        <h3>Cortex events</h3>{[...(research?.cortex_events ?? [])].reverse().slice(0, 10).map((e, i) =>
          <p key={i}>Tick {e.tick} · {e.accepted ? 'Accepted' : 'Rejected'} · {e.reason}</p>)}
        <h3>Suggested experiments</h3>{suggestions.map(s => <article className="discovery" key={s.spec.objective}>
          <h3>{s.spec.objective}</h3><p>{s.spec.hypothesis} · World tick {s.evidence.tick}</p>
          <button className="outline-button" onClick={() => { setSpec(s.spec); setSeedText(s.spec.seeds.join(', ')); setTab('experiments') }}>Open in builder</button>
        </article>)}
      </section>
    </div>}
    {tab === 'lineage' && <section className="panel research-card">
      <h2>Evolution tree</h2><p>Retained parent-child records. Select an organism to explore its neighborhood.</p>
      {focus !== null && <button className="outline-button" onClick={() => setFocus(null)}>Recent organisms</button>}
      <div className="lineage-scroll"><svg width={Math.max(520, ...[...new Set(records.map(r => r.generation))].map(g => records.filter(r => r.generation === g).length * 72 + 40))}
        height={Math.max(100, (new Set(records.map(r => r.generation)).size + 1) * 72)} role="img" aria-label="Parent child lineage tree">
        {(() => {
          const generations = [...new Set(records.map(r => r.generation))].sort((a,b) => a-b)
          const pos = new Map<number, [number, number]>()
          generations.forEach((g, row) => records.filter(r => r.generation === g).forEach((r, col) => pos.set(r.id, [40 + col * 72, 38 + row * 72])))
          return <>{records.map(r => {
            const p = r.parent === null ? undefined : pos.get(r.parent), c = pos.get(r.id)!
            return p && <line key={'line' + r.id} x1={p[0]} y1={p[1]} x2={c[0]} y2={c[1]} stroke="#397e79" />
          })}{records.map(r => {
            const [x,y] = pos.get(r.id)!
            return <g key={r.id} role="button" tabIndex={0} aria-label={'Inspect organism ' + r.id}
              onClick={() => setFocus(r.id)} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') setFocus(r.id) }}>
              <circle cx={x} cy={y} r="19" fill={r.death_tick === null ? '#21584f' : '#283345'} stroke={focus === r.id ? '#aaffef' : '#55e5cf'} />
              <text x={x} y={y+4} textAnchor="middle" fill="#e3f6f1" fontSize="11">#{r.id}</text>
              <text x={x} y={y+31} textAnchor="middle" fill="#8297aa" fontSize="10">G{r.generation}</text>
            </g>
          })}</>
        })()}
      </svg></div>
      <label className="cortex-field">Inspect retained ID<input type="number" min="1" value={focus ?? ''}
        onChange={e => setFocus(e.target.value ? Number(e.target.value) : null)} /></label>
      {selected && <div className="discovery"><h3>Organism #{selected.id}</h3>
        <p>Parent {selected.parent ?? 'Founder'} · Generation {selected.generation} · Born tick {selected.birth_tick} · Death {selected.death_tick ?? 'Alive'}</p>
        <pre>{JSON.stringify({ genome: selected.genome, mutation_differences: selected.mutation_differences,
          weight_mutations: selected.weight_mutations }, null, 2)}</pre></div>}
      {focus !== null && !selected && <p>Record unavailable or evicted.</p>}
    </section>}
    {tab === 'experiments' && <>
      <section className="panel research-card"><h2>Experiment builder</h2>
        <p>Proposals require approval before an isolated worker starts. Native and deterministic mock modes run offline.</p>
        <label className="cortex-field">Objective<input value={spec.objective} maxLength={300} onChange={e => setSpec({ ...spec, objective: e.target.value })} /></label>
        <label className="cortex-field">Hypothesis<input value={spec.hypothesis} maxLength={500} onChange={e => setSpec({ ...spec, hypothesis: e.target.value })} /></label>
        <div className="cortex-columns"><label className="cortex-field">Seeds, comma separated<input value={seedText} onChange={e => setSeedText(e.target.value)} /></label>
          <label className="cortex-field">Duration in ticks<input type="number" min="10" max="1000" value={spec.ticks}
            onChange={e => setSpec({ ...spec, ticks: Number(e.target.value) })} /></label></div>
        <div className="cortex-columns">{(['baseline', 'experimental'] as const).map(arm =>
          <div key={arm}><h3>{arm}</h3>
            {(['population', 'resources', 'mutation_rate'] as const).map(k => <label className="cortex-field" key={k}>{k.replace('_',' ')}
              <input type="number" step={k === 'mutation_rate' ? '.01' : '1'} value={spec[arm][k]}
                onChange={e => setSpec({ ...spec, [arm]: { ...spec[arm], [k]: Number(e.target.value) } })} /></label>)}
            <label className="cortex-field">Intelligence<select value={spec[arm].intelligence}
              onChange={e => setSpec({ ...spec, [arm]: { ...spec[arm], intelligence: e.target.value } })}>
              <option value="native">Native</option><option value="mock">Deterministic mock Cortex</option></select></label>
          </div>)}</div>
        <button className="primary-button" onClick={propose}>Propose experiment</button>
      </section>
      <section className="panel research-card"><h2>Experiments and comparison</h2>
        {jobs.map(j => <article className="discovery" key={j.id}><h3>{j.spec.objective}</h3>
          <p>{j.status} · {Math.round(j.progress * 100)}% · {j.spec.seeds.length} paired seeds</p>
          {j.status === 'awaiting_approval' && <button className="primary-button" onClick={() => act('experiments/' + j.id + '/start', { approved: true })}>Approve and start</button>}
          {['running', 'awaiting_approval'].includes(j.status) && <button className="outline-button" onClick={() => act('experiments/' + j.id + '/cancel')}>Cancel</button>}
          {j.comparison && <pre>{JSON.stringify(j.comparison, null, 2)}</pre>}
        </article>)}
      </section>
    </>}
    {tab === 'reports' && <section className="panel research-card"><h2>Scientific reports</h2>
      {jobs.filter(j => j.status === 'complete').map(j => <button key={j.id} className="outline-button" onClick={() => loadReport(j.id)}>{j.spec.objective}</button>)}
      {!jobs.some(j => j.status === 'complete') && <p>Complete an approved experiment to generate a report.</p>}
      {report && <><div className="cortex-actions">
        <a className="outline-button" href={'/api/experiments/' + reportId + '/report?format=markdown'} download>Export Markdown</a>
        <a className="outline-button" href={'/api/experiments/' + reportId + '/report'} download="report.json">Export JSON</a>
        <button className="outline-button" onClick={interpret}>Request AI interpretation</button></div>
        <p>Interpretation uses the configured Cortex provider and sends paired numeric differences. Cloud requests may incur charges.</p>
        <pre>{JSON.stringify(report, null, 2)}</pre></>}
    </section>}
    {tab === 'storage' && <section className="panel research-card"><h2>Research storage</h2>
      <p>Local SQLite records survive backend restarts. Export before deleting. The active world remains in memory.</p>
      {stored && Object.entries(stored).map(([kind,items]) => <p key={kind}>{kind} · {items.length} records</p>)}
      <div className="cortex-actions">
        <a className="outline-button" href="/api/research/storage" download="neural-genesis-research.json">Export stored JSON</a>
        <button className="outline-button" onClick={() => setDeleteConfirm(true)}>Delete stored research</button>
      </div>
      {deleteConfirm && <div className="discovery"><p>Delete all stored discoveries, lineage, experiments and reports? New observations will still be saved.</p>
        <button className="primary-button" onClick={clearStorage}>Confirm deletion</button>
        <button className="outline-button" onClick={() => setDeleteConfirm(false)}>Cancel</button></div>}
    </section>}
  </section>
}
