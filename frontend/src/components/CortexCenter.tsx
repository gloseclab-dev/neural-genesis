import { useEffect, useState } from 'react'
import { request } from '../simulation/types'
import { Icon } from './Icons'

type Mode = 'native' | 'local' | 'cloud'
type Provider = 'ollama' | 'mock' | 'openai' | 'gemini' | 'anthropic' | 'groq' | 'openrouter' | 'custom'
type Settings = { mode: Mode; provider: Provider; model: string; endpoint: string; consent: boolean
  interval: number; requests_per_minute: number; has_key: boolean }
type Event = { tick: number; accepted: boolean; reason: string
  proposal: { exploration: number; resource_seeking: number; resting: number } | null }
type State = { config: Settings; status: string; requests: number; latency_ms: number | null; fallback: boolean; events: Event[] }
const names: Record<Provider, string> = { ollama: 'Ollama', mock: 'Deterministic mock', openai: 'OpenAI',
  gemini: 'Google Gemini', anthropic: 'Anthropic', groq: 'Groq', openrouter: 'OpenRouter', custom: 'Custom OpenAI-compatible' }
const initial: Settings = { mode: 'native', provider: 'ollama', model: '', endpoint: '', consent: false,
  interval: 30, requests_per_minute: 4, has_key: false }

export function CortexCenter({ close }: { close: () => void }) {
  const [state, setState] = useState<State | null>(null)
  const [form, setForm] = useState<Settings>(initial)
  const [key, setKey] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [models, setModels] = useState<string[]>([])
  useEffect(() => {
    let active = true
    request<State>('cortex').then(s => { if (active) { setState(s); setForm(s.config) } })
      .catch(() => { if (active) setMessage('Unable to load Cortex configuration.') })
    const timer = setInterval(() => request<State>('cortex').then(s => { if (active) setState(s) }).catch(() => {}), 2000)
    return () => { active = false; clearInterval(timer) }
  }, [])
  function changeMode(mode: Mode) {
    setForm({ ...form, mode, provider: mode === 'cloud' ? 'openai' : 'ollama', model: '', endpoint: '', consent: false })
    setKey(''); setModels([]); setMessage('')
  }
  function payload() {
    const { has_key: _hasKey, ...values } = form
    return { ...values, ...(form.mode === 'cloud' && key ? { api_key: key } : {}) }
  }
  async function action(kind: 'test' | 'models' | 'apply') {
    setBusy(true); setMessage('')
    try {
      if (kind === 'apply') {
        const next = await request<State>('cortex', 'PUT', payload())
        setState(next); setForm(next.config); setKey(''); setMessage('Configuration applied.')
      } else if (kind === 'models') {
        const result = await request<{ models: string[] }>('cortex/models', 'POST', payload())
        setModels(result.models); setMessage(result.models.length + ' local models discovered.')
      } else {
        const result = await request<{ status: string; latency_ms: number }>('cortex/test', 'POST', payload())
        setMessage(result.status + ' · ' + result.latency_ms + ' ms')
      }
    } catch { setMessage('Request failed. Check configuration, consent, credentials and request budget.') }
    finally { setBusy(false) }
  }
  return <div className="modal-backdrop" onClick={close}>
    <div className="panel cortex-modal" role="dialog" aria-modal="true" aria-label="Cortex control center" onClick={e => e.stopPropagation()}>
      <div className="cortex-title"><div className="section-title"><Icon name="dna" /><h2>Cortex control center</h2></div>
        <button className="outline-button" onClick={close}>Close</button></div>
      <div className="cortex-columns">
        <div>
          <label className="cortex-field">Intelligence mode
            <select value={form.mode} onChange={e => changeMode(e.target.value as Mode)}>
              <option value="native">Native evolution</option><option value="local">Local intelligence</option>
              <option value="cloud">Cloud intelligence</option></select></label>
          {form.mode !== 'native' && <>
            <label className="cortex-field">Provider
              <select value={form.provider} onChange={e => { setForm({ ...form, provider: e.target.value as Provider,
                model: '', endpoint: '', consent: false }); setKey(''); setModels([]) }}>
                {(form.mode === 'local' ? ['ollama', 'mock'] as Provider[] :
                  ['openai', 'gemini', 'anthropic', 'groq', 'openrouter', 'custom'] as Provider[])
                  .map(p => <option key={p} value={p}>{names[p]}</option>)}</select></label>
            <label className="cortex-field">Model identifier
              <input value={form.model} list="cortex-models" placeholder={form.provider === 'mock' ? 'mock' : 'Enter model ID'}
                onChange={e => setForm({ ...form, model: e.target.value })} />
              <datalist id="cortex-models">{models.map(m => <option key={m} value={m} />)}</datalist></label>
            {(form.provider === 'ollama' || form.provider === 'custom') && <label className="cortex-field">Endpoint
              <input value={form.endpoint} placeholder={form.provider === 'ollama' ? 'http://127.0.0.1:11434' : 'https://your-host/v1'}
                onChange={e => setForm({ ...form, endpoint: e.target.value })} /></label>}
            {form.mode === 'cloud' && <>
              <label className="cortex-field">API key
                <input type="password" autoComplete="new-password" value={key} placeholder="Enter key for this session"
                  onChange={e => setKey(e.target.value)} /></label>
              <label className="consent"><input type="checkbox" checked={form.consent}
                onChange={e => setForm({ ...form, consent: e.target.checked })} />
                I authorize sending aggregate simulation data to this provider. Requests may incur charges.</label>
            </>}
          </>}
          <label className="cortex-field">Strategy interval (seconds)
            <input type="number" min="10" max="3600" value={form.interval}
              onChange={e => setForm({ ...form, interval: Number(e.target.value) })} /></label>
          <label className="cortex-field">Requests per minute
            <input type="number" min="1" max="30" value={form.requests_per_minute}
              onChange={e => setForm({ ...form, requests_per_minute: Number(e.target.value) })} /></label>
          <div className="cortex-actions">
            {form.provider === 'ollama' && form.mode === 'local' &&
              <button className="outline-button" disabled={busy} onClick={() => action('models')}>Discover models</button>}
            <button className="outline-button" disabled={busy} onClick={() => action('test')}>Test connection</button>
            <button className="primary-button" disabled={busy} onClick={() => action('apply')}>Apply configuration</button>
          </div>
          {message && <p className="cortex-message" role="status">{message}</p>}
        </div>
        <div className="cortex-status">
          <div className="section-title"><Icon name="activity" /><h2>Cortex activity</h2></div>
          <p>Status <strong>{state?.status ?? 'loading'}</strong></p>
          <p>Native fallback <strong>{state?.fallback ? 'Active' : 'Off'}</strong></p>
          <p>Requests <strong>{state?.requests ?? 0}</strong></p>
          <p>Last latency <strong>{state?.latency_ms == null ? '—' : state.latency_ms + ' ms'}</strong></p>
          <button className="outline-button" onClick={() => request<State>('cortex/cancel', 'POST')
            .then(setState).catch(() => setMessage('Unable to cancel the request.'))}>Cancel strategy request</button>
          <div className="timeline"><h3>Proposal timeline</h3>
            {!state?.events.length && <span>No proposals recorded.</span>}
            {[...(state?.events ?? [])].reverse().map((event, i) => <div className="timeline-event" key={i}>
              <strong className={event.accepted ? 'accepted' : 'rejected'}>{event.accepted ? 'Accepted' : 'Rejected'}</strong>
              <span>Tick {event.tick} · {event.reason}</span>
              {event.proposal && <small>Explore {event.proposal.exploration} · Seek {event.proposal.resource_seeking} · Rest {event.proposal.resting}</small>}
            </div>)}
          </div>
        </div>
      </div>
    </div>
  </div>
}
