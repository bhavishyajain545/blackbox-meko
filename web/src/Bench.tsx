import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ErrorBar, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, type Bench as BenchData, type Spread } from './api'

const NAMES: Record<string, string> = { meko: 'With Meko', stuffed: 'Without Meko (context stuffing)', none: 'Without any context' }
const COLORS: Record<string, string> = { meko: '#f97316', stuffed: '#64748b', none: '#38bdf8' }
const CHECKS = ['severity', 'root_cause', 'action', 'verdict']

const num = (v: number, digits = 0) => v.toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits })
/** "mean ± sd" with the range underneath, or just the value when there was one repetition. */
function Pm({ s, digits = 0, unit = '' }: { s: Spread; digits?: number; unit?: string }) {
  if (s.values.length < 2) return <>{num(s.mean, digits)}{unit}</>
  return <><span className="text-white">{num(s.mean, digits)}{unit}</span> <span className="text-muted">± {num(s.sd, digits)}</span>
    <div className="text-[11px] text-muted">{num(s.min, digits)} to {num(s.max, digits)}</div></>
}

function timeNote(meko: number, stuffed: number): string {
  const ratio = stuffed ? meko / stuffed : 1
  if (ratio > 1.1) return 'Meko is slower: every Meko call is counted'
  if (ratio < 0.9) return 'Meko is faster, with every Meko call counted'
  return 'about the same, with every Meko call counted'
}

const one = (v: number): Spread => ({ mean: v ?? 0, sd: 0, min: v ?? 0, max: v ?? 0, values: [v ?? 0] })
/** The per-repetition spread of an arm; a result file from before repetitions has none, so fall back to the totals. */
function spreadOf(data: BenchData, m: string): Record<string, Spread> {
  const a = data.arms[m]
  return data.spread?.[m] ?? { tokens_per_incident: one(a.tokens_per_incident), mean_wall_s: one(a.mean_wall_s), quality: one(a.quality),
    cost_per_incident_usd: one(a.cost_per_incident_usd ?? a.cost_usd / Math.max(1, a.runs)) }
}

function ArmTable({ data, testid }: { data: BenchData; testid: string }) {
  const modes = Object.keys(data.arms)
  const many = (data.reps ?? 1) > 1
  return (
    <div className="overflow-x-auto rounded-2xl border border-line bg-panel">
      <table className="w-full text-sm" data-testid={testid}>
        <thead className="text-left text-xs uppercase tracking-wide text-muted">
          <tr>{['Arm', 'Runs', 'Tokens / incident', 'Time / incident', 'Cost / incident', 'Quality (0 to 1)', 'All four right'].map(h => <th key={h} className="px-4 py-3 font-medium">{h}</th>)}</tr>
        </thead>
        <tbody>
          {modes.map(m => { const a = data.arms[m]; const s = spreadOf(data, m); return (
            <tr key={m} className="border-t border-line align-top">
              <td className="px-4 py-3 font-medium text-white"><span className="mr-2 inline-block h-2.5 w-2.5 rounded-sm" style={{ background: COLORS[m] }} />{NAMES[m] ?? m}</td>
              <td className="px-4 py-3 tabular-nums">{a.runs}{a.errors ? <span className="text-rose-300"> ({a.errors} failed)</span> : ''}</td>
              <td className="px-4 py-3 tabular-nums"><Pm s={s.tokens_per_incident} /></td>
              <td className="px-4 py-3 tabular-nums"><Pm s={s.mean_wall_s} digits={1} unit=" s" /></td>
              <td className="px-4 py-3 tabular-nums">$<Pm s={s.cost_per_incident_usd} digits={4} /></td>
              <td className="px-4 py-3 tabular-nums"><Pm s={s.quality} digits={3} /></td>
              <td className="px-4 py-3 tabular-nums">{a.all_four_right}/{a.runs}</td>
            </tr>) })}
        </tbody>
      </table>
      <div className="border-t border-line px-4 py-2 text-[11px] text-muted">{many ? `Mean ± standard deviation across ${data.reps} repetitions of the ${data.incidents} incidents, with the lowest and highest repetition underneath.` : `One repetition of the ${data.incidents} incidents.`}</div>
    </div>
  )
}

export function Bench() {
  const [data, setData] = useState<BenchData | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { api.bench().then(setData).catch(e => setError(String(e.message))) }, [])
  if (error) return <p className="p-8 text-sm text-muted">No benchmark results yet ({error}). Run <code className="font-mono">python -m blackbox.bench</code>.</p>
  if (!data) return <p className="p-8 text-sm text-muted">Loading…</p>

  const modes = Object.keys(data.arms)
  const reps = data.reps ?? 1
  const ids: string[] = [...new Set(data.rows.map(r => r.incident))]
  // per incident: mean tokens across repetitions, with the lowest and highest as the error bar
  const perIncident = ids.map(id => {
    const row: Record<string, any> = { incident: id }
    for (const m of modes) {
      const values = data.rows.filter(r => r.incident === id && r.mode === m).map(r => r.tokens.total as number)
      const mean = values.reduce((a, b) => a + b, 0) / Math.max(1, values.length)
      row[m] = Math.round(mean)
      row[`${m}_range`] = [Math.round(mean - Math.min(...values)), Math.round(Math.max(...values) - mean)]
    }
    return row
  })
  const accuracy = CHECKS.map(check => Object.fromEntries([['check', check.replace('_', ' ')], ...modes.map(m => [m, Math.round(data.arms[m].accuracy[check] * 100)])]))
  const r = data.reduction
  const f = r?.factor_by_rep
  const tip = { contentStyle: { background: '#12151c', border: '1px solid #262b37', borderRadius: 8, fontSize: 12 }, cursor: { fill: '#ffffff08' } }
  const large = data.large
  const past = data.history?.[0]

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6" data-testid="bench">
      <div>
        <h2 className="text-2xl font-semibold text-white">Same crew, same {data.incidents} incidents, three ways of giving it context</h2>
        <p className="mt-1 text-sm text-muted">{data.arms[modes[0]].runs} runs per arm ({reps} {reps === 1 ? 'repetition' : 'repetitions'}), measured on {data.generated_at.slice(0, 10)} with {data.model}. Token counts are the model's own usage figures. Quality is scored against a fixed answer key: severity, root cause, action and reviewer verdict, one point each.</p>
      </div>
      {r && (
        <div className="grid gap-3 sm:grid-cols-3">
          <Stat label="Fewer tokens than context stuffing" value={`${r.total_tokens_factor}×`} testid="factor"
            note={f && f.values.length > 1 ? `${f.min.toFixed(2)}× to ${f.max.toFixed(2)}× across ${f.values.length} repetitions · ${r.total_tokens_saved_pct}% of tokens saved` : `${r.total_tokens_saved_pct}% of all tokens saved`} />
          <Stat label="Quality, Meko vs stuffing" value={`${data.arms.meko.quality.toFixed(3)} vs ${data.arms.stuffed.quality.toFixed(3)}`} note={`${data.arms.meko.all_four_right}/${data.arms.meko.runs} and ${data.arms.stuffed.all_four_right}/${data.arms.stuffed.runs} runs fully right`} />
          <Stat label="Time per incident, Meko vs stuffing" value={`${data.arms.meko.mean_wall_s.toFixed(0)} s vs ${data.arms.stuffed.mean_wall_s.toFixed(0)} s`} note={timeNote(data.arms.meko.mean_wall_s, data.arms.stuffed.mean_wall_s)} />
        </div>
      )}
      <ArmTable data={data} testid="bench-table" />
      <div className="grid gap-6 lg:grid-cols-2">
        <Chart title={reps > 1 ? `Tokens per incident (mean of ${reps} runs; bars show lowest and highest)` : 'Tokens per incident'}>
          <BarChart data={perIncident}><CartesianGrid stroke="#262b37" vertical={false} /><XAxis dataKey="incident" tick={{ fill: '#8b93a7', fontSize: 10 }} tickFormatter={v => v.replace('INC-', '')} /><YAxis tick={{ fill: '#8b93a7', fontSize: 11 }} /><Tooltip {...tip} /><Legend wrapperStyle={{ fontSize: 12 }} />
            {modes.map(m => <Bar key={m} dataKey={m} name={NAMES[m]} fill={COLORS[m]} radius={[3, 3, 0, 0]}>{reps > 1 && <ErrorBar dataKey={`${m}_range`} width={3} strokeWidth={1} stroke="#e6e9f0" />}</Bar>)}</BarChart>
        </Chart>
        <Chart title="Share of decisions that match the answer key (%)">
          <BarChart data={accuracy}><CartesianGrid stroke="#262b37" vertical={false} /><XAxis dataKey="check" tick={{ fill: '#8b93a7', fontSize: 11 }} /><YAxis domain={[0, 100]} tick={{ fill: '#8b93a7', fontSize: 11 }} /><Tooltip {...tip} /><Legend wrapperStyle={{ fontSize: 12 }} />
            {modes.map(m => <Bar key={m} dataKey={m} name={NAMES[m]} fill={COLORS[m]} radius={[3, 3, 0, 0]} />)}</BarChart>
        </Chart>
      </div>

      {large && large.reduction && (
        <section className="space-y-3" data-testid="bench-large">
          <h2 className="text-xl font-semibold text-white">A harder case: the knowledge base is {Math.round((large.knowledge_base?.approx_tokens ?? 0) / Math.max(1, data.knowledge_base?.approx_tokens ?? 1))} times larger</h2>
          <p className="text-sm text-muted">The same 12 incidents, with {(large.knowledge_base?.runbooks ?? 0) - (data.knowledge_base?.runbooks ?? 0)} more runbooks added for other services, several about look-alike failures (about {num(large.knowledge_base?.approx_tokens ?? 0)} tokens in all, against {num(data.knowledge_base?.approx_tokens ?? 0)}). {large.reps === 1 ? 'One run per incident per arm.' : `${large.reps} repetitions.`}</p>
          <div className="grid gap-3 sm:grid-cols-3">
            <Stat label="Fewer tokens than context stuffing" value={`${large.reduction.total_tokens_factor}×`} note={`${num(large.arms.meko.tokens_per_incident)} against ${num(large.arms.stuffed.tokens_per_incident)} tokens per incident`} testid="factor-large" />
            <Stat label="Quality, Meko vs stuffing" value={`${large.arms.meko.quality.toFixed(3)} vs ${large.arms.stuffed.quality.toFixed(3)}`} note={`${large.arms.meko.all_four_right}/${large.arms.meko.runs} and ${large.arms.stuffed.all_four_right}/${large.arms.stuffed.runs} incidents fully right`} />
            <Stat label="Cost per incident, Meko vs stuffing" value={`$${large.arms.meko.cost_per_incident_usd.toFixed(3)} vs $${large.arms.stuffed.cost_per_incident_usd.toFixed(3)}`} note="list price, no caching discount" />
          </div>
          <ArmTable data={large} testid="bench-large-table" />
        </section>
      )}

      <p className="text-xs leading-relaxed text-muted">Method: each repetition runs the incidents once, in the same order, at temperature 0, and every incident goes through all arms before the next one starts. "Context stuffing" pastes every runbook, the policy and all past-incident notes into each agent's prompt. "With Meko" asks Meko's context_search for the relevant items and writes each lesson back to shared memory; each repetition starts from its own freshly seeded datapack. Time is wall-clock per incident and, for the Meko arm, includes every Meko call. Cost uses Google's list price for this model (${data.price_per_million.input} per million input tokens, ${data.price_per_million.output} per million output tokens, no caching discount). Work done inside Meko is not counted in tokens.
        {past?.reduction && <> An earlier single run on {String(past.generated_at).slice(0, 10)} measured {past.reduction.total_tokens_factor}× at quality {past.arms.meko?.quality?.toFixed(3)} against {past.arms.stuffed?.quality?.toFixed(3)}; it is kept in results/history.</>} Full method and limits: docs/METRICS.md.</p>
    </div>
  )
}

function Stat({ label, value, note, testid }: { label: string; value: string; note: string; testid?: string }) {
  return <div className="rounded-2xl border border-line bg-panel p-5"><div className="text-xs uppercase tracking-wide text-muted">{label}</div><div className="mt-1 text-3xl font-semibold text-white tabular-nums" data-testid={testid}>{value}</div><div className="mt-1 text-xs text-muted">{note}</div></div>
}
function Chart({ title, children }: { title: string; children: React.ReactElement }) {
  return <div className="rounded-2xl border border-line bg-panel p-4"><h3 className="mb-3 text-sm font-semibold text-slate-200">{title}</h3><div className="h-72"><ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer></div></div>
}
