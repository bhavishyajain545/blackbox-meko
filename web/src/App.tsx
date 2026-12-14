import { Component, useCallback, useEffect, useState, type ReactNode } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Activity, BookOpen, Brain, Download, FileText, Gauge, ListTree, Loader2, MessageCircleQuestion, Play, Radio } from 'lucide-react'
import { api, STATIC, type Brief, type Detail, type Meta } from './api'
import { Timeline, pretty } from './Timeline'
import { Bench } from './Bench'

const STATUS: Record<string, { label: string; cls: string }> = {
  approved: { label: 'Fixed by the crew', cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30' },
  escalated: { label: 'Sent to a human', cls: 'bg-amber-500/15 text-amber-300 border-amber-500/30' },
  interrupted: { label: 'Interrupted', cls: 'bg-rose-500/15 text-rose-300 border-rose-500/30' },
}
/** One view that fails to render shows a message instead of blanking the whole page. */
class Boundary extends Component<{ children: ReactNode }, { error: string }> {
  state = { error: '' }
  static getDerivedStateFromError(error: Error) { return { error: error.message || String(error) } }
  render() {
    return this.state.error ? <p className="p-8 text-sm text-rose-200" role="alert">This view could not be shown: {this.state.error}</p> : this.props.children
  }
}

const Badge = ({ status }: { status: string }) => {
  const s = STATUS[status] ?? { label: status, cls: 'bg-line text-muted border-line' }
  return <span data-testid="status" className={`whitespace-nowrap rounded-full border px-2 py-0.5 text-[11px] font-medium ${s.cls}`}>{s.label}</span>
}

export default function App() {
  const [view, setView] = useState<'incidents' | 'bench' | 'health'>('incidents')
  const [meta, setMeta] = useState<Meta | null>(null)
  const [list, setList] = useState<Brief[] | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [detail, setDetail] = useState<Detail | null>(null)
  const [tab, setTab] = useState<'timeline' | 'explain' | 'report'>('timeline')
  const [report, setReport] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState<string>('')

  const refresh = useCallback(async (pick?: string) => {
    try {
      const rows = await api.incidents()
      setList(rows)
      setSelected(current => pick ?? current ?? rows[0]?.conversation_id ?? null)
    } catch (e: any) { setError(e.message) }
  }, [])

  useEffect(() => { api.meta().then(setMeta).catch(e => setError(e.message)); refresh() }, [refresh])
  useEffect(() => {
    if (!selected) return
    setDetail(null); setReport('')
    let current = true  // a slower answer for a decision the reader has already left must not replace this one
    api.incident(selected).then(d => { if (current) setDetail(d) }).catch(e => { if (current) setError(e.message) })
    return () => { current = false }
  }, [selected])
  useEffect(() => {
    if (tab !== 'report' || !selected || report) return
    let current = true
    api.report(selected).then(text => { if (current) setReport(text) })
    return () => { current = false }
  }, [tab, selected, report])

  const follow = async (runId: string, label: string) => {
    for (;;) {
      const run = await api.runStatus(runId)
      const steps = run.steps.map((s: any) => s.step).join(' → ')
      setBusy(`${label}${steps ? ': ' + steps : ''}`)
      if (run.state !== 'running') {
        setBusy('')
        if (run.state === 'error') setError(run.error)
        // a run that stopped because Meko or the model did not answer (not a simulated crash) must say so
        else if (run.status === 'failed' && run.error_note && !String(run.error_note).startsWith('simulated crash'))
          setError(`The run stopped: ${run.error_note}. The steps it finished are stored in Meko, so it can be resumed.`)
        if (run.conversation_id) {
          await refresh(run.conversation_id)
          setDetail(await api.incident(run.conversation_id, true)); setReport(''); setTab('timeline')
        }
        return
      }
      await new Promise(r => setTimeout(r, 900))
    }
  }
  const start = async (incidentId: string, failAt: string | null) => {
    setError(''); setBusy('Starting the crew')
    try { await follow((await api.run(incidentId, failAt)).run_id, 'Crew working') } catch (e: any) { setBusy(''); setError(e.message) }
  }
  const resume = async () => {
    if (!detail) return
    setError(''); setBusy('Reading the trace back from Meko')
    try { await follow((await api.resume(detail.conversation_id)).run_id, 'Resumed') } catch (e: any) { setBusy(''); setError(e.message) }
  }

  const promote = async () => {
    if (!detail) return
    setError('')
    try { await api.promote(detail.conversation_id); setDetail(await api.incident(detail.conversation_id)); api.meta().then(setMeta) } catch (e: any) { setError(e.message) }
  }

  return (
    <div className="flex h-full flex-col">
      <header className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-line bg-panel px-5 py-3">
        <div className="flex items-center gap-3">
          <div className="grid h-9 w-9 place-items-center rounded-xl bg-ink ring-1 ring-line"><Radio size={18} className="text-accent" /></div>
          <div><div className="text-base font-semibold leading-tight text-white">Blackbox</div><div className="text-[11px] leading-tight text-muted">Why did the agent do that? Answered from the Meko trace.</div></div>
        </div>
        <nav className="flex gap-1 rounded-xl bg-ink p-1 text-sm">
          {([['incidents', 'Decisions', ListTree], ['bench', 'Token benchmark', Gauge], ['health', 'Context health', Activity]] as const).map(([key, label, Icon]) => (
            <button key={key} data-testid={`nav-${key}`} onClick={() => setView(key)} className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 ${view === key ? 'bg-raised text-white' : 'text-muted hover:text-slate-200'}`}><Icon size={15} />{label}</button>
          ))}
        </nav>
        <div className="ml-auto flex flex-wrap items-center gap-2 text-[11px] text-muted" data-testid="meta">
          {meta?.datapack && <>
            <span className="flex items-center gap-1 rounded-full border border-line px-2 py-1"><Brain size={12} className="text-fuchsia-300" />{meta.datapack.memory_count} memories</span>
            <span className="flex items-center gap-1 rounded-full border border-line px-2 py-1"><BookOpen size={12} className="text-cyan-300" />{meta.datapack.knowledge_base_file_count} documents</span>
          </>}
          {meta && <span className="rounded-full border border-line px-2 py-1">{meta.model}</span>}
          <span className={`rounded-full border px-2 py-1 ${STATIC ? 'border-line' : meta?.fake ? 'border-amber-500/40 text-amber-300' : 'border-emerald-500/40 text-emerald-300'}`}>
            {STATIC ? `Recorded from Meko${meta?.recorded_at ? ' on ' + meta.recorded_at.slice(0, 10) : ''}` : meta?.fake ? 'Offline stand-in, not Meko' : 'Live on Meko'}</span>
        </div>
      </header>
      {error && <div className="border-b border-rose-500/30 bg-rose-500/10 px-5 py-2 text-sm text-rose-200" role="alert">{error} <button className="ml-2 underline" onClick={() => setError('')}>dismiss</button></div>}

      {view === 'bench' && <div className="flex-1 overflow-y-auto"><Boundary><Bench /></Boundary></div>}
      {view === 'health' && <div className="flex-1 overflow-y-auto"><Boundary><Health /></Boundary></div>}
      {view === 'incidents' && (
        <div className="flex min-h-0 flex-1">
          <aside className="flex w-80 shrink-0 flex-col border-r border-line bg-panel/50">
            {!STATIC && <RunPanel onRun={start} busy={busy} />}
            <div className="px-4 pb-1 pt-3 text-xs font-semibold uppercase tracking-wider text-muted">{list ? `${list.length} decisions, read from Meko` : 'Loading from Meko…'}</div>
            <div className="flex-1 space-y-1 overflow-y-auto p-2" data-testid="incident-list">
              {list?.map(row => (
                <button key={row.conversation_id} data-testid="incident-row" onClick={() => { setSelected(row.conversation_id); setTab('timeline') }}
                  className={`w-full rounded-xl border p-3 text-left transition ${selected === row.conversation_id ? 'border-accent/60 bg-raised' : 'border-transparent hover:bg-raised/60'}`}>
                  <div className="flex items-center justify-between gap-2"><span className="font-mono text-xs text-slate-300">{row.incident.id}</span><Badge status={row.status} /></div>
                  <div className="mt-1 text-sm font-medium text-white">{row.incident.service}</div>
                  <div className="mt-0.5 line-clamp-2 text-xs text-muted">{row.incident.alert}</div>
                  <div className="mt-1.5 text-[11px] text-muted">{row.decisions.severity ?? '—'} · {pretty(row.decisions.action)} · {row.tokens.toLocaleString()} tokens</div>
                </button>
              ))}
              {list?.length === 0 && <p className="p-4 text-sm text-muted">No decisions yet. Run an incident above.</p>}
            </div>
          </aside>
          <main className="min-w-0 flex-1 overflow-y-auto">
            {!detail && <div className="grid h-full place-items-center text-sm text-muted">{selected ? <span className="flex items-center gap-2"><Loader2 className="animate-spin" size={16} /> Reading the trace from Meko…</span> : 'Pick a decision on the left.'}</div>}
            {detail && (
              <div className="mx-auto max-w-4xl p-6" data-testid="detail">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2"><span className="font-mono text-sm text-muted">{detail.incident.id}</span><Badge status={detail.status} /></div>
                    <h1 className="mt-1 text-2xl font-semibold text-white">{detail.incident.service}</h1>
                  </div>
                  <div className="flex flex-wrap gap-2 text-xs">
                    {[['Severity', detail.decisions.severity], ['Cause', pretty(detail.decisions.root_cause)], ['Action', pretty(detail.decisions.action)], ['Review', detail.decisions.verdict]].map(([k, v]) => (
                      <div key={k} className="rounded-lg border border-line bg-panel px-2.5 py-1.5"><div className="text-[10px] uppercase tracking-wide text-muted">{k}</div><div className="font-medium text-slate-100">{v ?? '—'}</div></div>
                    ))}
                    <div className="rounded-lg border border-line bg-panel px-2.5 py-1.5"><div className="text-[10px] uppercase tracking-wide text-muted">Tokens · time</div><div className="font-medium text-slate-100 tabular-nums">{detail.tokens.toLocaleString()} · {(detail.latency_ms / 1000).toFixed(0)} s</div></div>
                  </div>
                </div>
                <div className="mt-5 flex gap-1 border-b border-line text-sm">
                  {([['timeline', 'Decision timeline', ListTree], ['explain', 'Explain this decision', MessageCircleQuestion], ['report', 'Audit report', FileText]] as const).map(([key, label, Icon]) => (
                    <button key={key} data-testid={`tab-${key}`} onClick={() => setTab(key)} className={`-mb-px flex items-center gap-1.5 border-b-2 px-3 py-2 ${tab === key ? 'border-accent text-white' : 'border-transparent text-muted hover:text-slate-200'}`}><Icon size={15} />{label}</button>
                  ))}
                </div>
                <div className="pt-5"><Boundary key={`${detail.conversation_id}-${tab}`}>
                  {tab === 'timeline' && <Timeline detail={detail} onResume={resume} onPromote={promote} canAct={!STATIC && !busy} live={!STATIC} />}
                  {tab === 'explain' && (
                    <ol className="space-y-3" data-testid="explain">
                      <p className="text-sm text-muted">Written for someone who has never seen this system. Every sentence is assembled from the trace stored in Meko; no model writes this page.</p>
                      {detail.explanation.map((p, i) => (
                        <li key={i} className="rounded-2xl border border-line bg-panel p-4">
                          <div className="flex items-baseline gap-2"><span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-accent/20 text-xs font-semibold text-orange-300">{i + 1}</span><h3 className="font-semibold text-white">{p.title}</h3><span className="text-xs text-muted">{p.who}</span></div>
                          <p className="mt-2 text-sm leading-relaxed text-slate-300">{p.text}</p>
                        </li>
                      ))}
                    </ol>
                  )}
                  {tab === 'report' && (
                    <div data-testid="report">
                      <div className="mb-3 flex items-center justify-between gap-3 text-xs text-muted">
                        <span>{detail.report_hash ? <>Stored in Meko as an artifact, hash <span className="font-mono">{detail.report_hash.slice(0, 16)}…</span></> : 'Generated from the trace.'}</span>
                        {report && <a download={`audit-${detail.incident.id}.md`} href={`data:text/markdown;charset=utf-8,${encodeURIComponent(report)}`} className="flex items-center gap-1 rounded-lg border border-line px-2.5 py-1.5 text-slate-200 hover:bg-raised"><Download size={13} /> Download</a>}
                      </div>
                      <div className="prose-report overflow-x-auto rounded-2xl border border-line bg-panel p-6">{report ? <Markdown remarkPlugins={[remarkGfm]}>{report}</Markdown> : 'Loading…'}</div>
                    </div>
                  )}
                </Boundary></div>
              </div>
            )}
          </main>
        </div>
      )}
    </div>
  )
}

function RunPanel({ onRun, busy }: { onRun: (id: string, failAt: string | null) => void; busy: string }) {
  const [scenarios, setScenarios] = useState<Brief['incident'][]>([])
  const [pick, setPick] = useState('')
  const [failAt, setFailAt] = useState('')
  useEffect(() => { api.scenarios().then(s => { setScenarios(s); setPick(s[0]?.id ?? '') }) }, [])
  return (
    <div className="space-y-2 border-b border-line p-3" data-testid="run-panel">
      <select aria-label="Incident to run" value={pick} onChange={e => setPick(e.target.value)} className="w-full rounded-lg border border-line bg-ink px-2 py-1.5 text-sm text-slate-200">
        {scenarios.map(s => <option key={s.id} value={s.id}>{s.id} · {s.service}</option>)}
      </select>
      <div className="flex gap-2">
        <select aria-label="Simulate a crash" value={failAt} onChange={e => setFailAt(e.target.value)} className="min-w-0 flex-1 rounded-lg border border-line bg-ink px-2 py-1.5 text-xs text-slate-300">
          <option value="">Run to the end</option><option value="fixer">Crash before the fixer</option><option value="reviewer">Crash before the reviewer</option><option value="record">Crash after the fix is applied, before it is recorded</option>
        </select>
        <button data-testid="run" disabled={!!busy || !pick} onClick={() => onRun(pick, failAt || null)} className="flex items-center gap-1.5 rounded-lg bg-accent px-3 py-1.5 text-sm font-semibold text-black disabled:opacity-50"><Play size={14} /> Run</button>
      </div>
      {busy && <div className="flex items-center gap-2 text-xs text-orange-300" data-testid="busy"><Loader2 size={13} className="animate-spin" />{busy}</div>}
    </div>
  )
}

function Health() {
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  useEffect(() => { api.health().then(setData).catch(e => setError(e.message)) }, [])
  if (error) return <p className="p-8 text-sm text-muted">Context health is not available: {error}</p>
  if (!data) return <p className="p-8 text-sm text-muted">Asking Meko…</p>
  const open = (data.todos ?? []).filter((t: any) => t.state === 'todo')
  return (
    <div className="mx-auto max-w-4xl space-y-5 p-6" data-testid="health">
      <div>
        <h2 className="text-2xl font-semibold text-white">How well did Meko answer the crew's questions?</h2>
        <p className="mt-1 text-sm text-muted">This is Meko's own self-learning report for the datapack (selflearning_status): how many of the crew's context searches found a strong match, and what to add so the next search does.</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="rounded-2xl border border-line bg-panel p-5"><div className="text-xs uppercase tracking-wide text-muted">Searches with a strong match</div><div className="mt-1 text-4xl font-semibold text-white">{data.quality?.pct ?? '—'}%</div></div>
        <div className="rounded-2xl border border-line bg-panel p-5"><div className="text-xs uppercase tracking-wide text-muted">Searches counted</div><div className="mt-1 text-4xl font-semibold text-white">{data.quality?.searches ?? '—'}</div></div>
        <div className="rounded-2xl border border-line bg-panel p-5"><div className="text-xs uppercase tracking-wide text-muted">Open to-dos</div><div className="mt-1 text-4xl font-semibold text-white">{open.length}</div></div>
      </div>
      {open.map((t: any) => (
        <div key={t.id} className="rounded-2xl border border-line bg-panel p-4">
          <h3 className="font-semibold text-white">{t.title}</h3><p className="mt-1 text-sm text-slate-300">{t.why}</p>
          {t.examples?.length > 0 && <ul className="mt-2 space-y-1 text-xs text-muted">{t.examples.map((e: string) => <li key={e} className="truncate">“{e}…”</li>)}</ul>}
        </div>
      ))}
      {open.length === 0 && <p className="text-sm text-muted">Nothing to fix right now.</p>}
    </div>
  )
}
