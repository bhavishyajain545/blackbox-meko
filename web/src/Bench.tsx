import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, type Bench as BenchData } from './api'

const NAMES: Record<string, string> = { meko: 'With Meko', stuffed: 'Without Meko (context stuffing)', none: 'Without any context' }
const COLORS: Record<string, string> = { meko: '#f97316', stuffed: '#64748b', none: '#38bdf8' }

export function Bench() {
  const [data, setData] = useState<BenchData | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { api.bench().then(setData).catch(e => setError(String(e.message))) }, [])
  if (error) return <p className="p-8 text-sm text-muted">No benchmark results yet ({error}). Run <code className="font-mono">python -m blackbox.bench</code>.</p>
  if (!data) return <p className="p-8 text-sm text-muted">Loading…</p>

  const modes = Object.keys(data.arms)
  const ids: string[] = [...new Set(data.rows.map(r => r.incident))]
  const perIncident = ids.map(id => Object.fromEntries([['incident', id], ...modes.map(m => [m, data.rows.find(r => r.incident === id && r.mode === m)?.tokens.total ?? 0])]))
  const accuracy = ['severity', 'root_cause', 'action', 'verdict'].map(check => Object.fromEntries([['check', check.replace('_', ' ')], ...modes.map(m => [m, Math.round(data.arms[m].accuracy[check] * 100)])]))
  const r = data.reduction
  const tip = { contentStyle: { background: '#12151c', border: '1px solid #262b37', borderRadius: 8, fontSize: 12 }, cursor: { fill: '#ffffff08' } }

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6" data-testid="bench">
      <div>
        <h2 className="text-2xl font-semibold text-white">Same crew, same {data.incidents} incidents, three ways of giving it context</h2>
        <p className="mt-1 text-sm text-muted">Measured on {data.generated_at.slice(0, 10)} with {data.model}. Token counts are the model's own usage figures. Quality is scored against a fixed answer key: severity, root cause, action and reviewer verdict, one point each.</p>
      </div>
      {r && (
        <div className="grid gap-3 sm:grid-cols-3">
          <Stat label="Fewer tokens than context stuffing" value={`${r.total_tokens_factor}×`} note={`${r.total_tokens_saved_pct}% of all tokens saved`} testid="factor" />
          <Stat label="Fewer input tokens" value={`${r.input_tokens_factor}×`} note="prompt side only" />
          <Stat label="Quality difference vs stuffing" value={`${r.quality_delta > 0 ? '+' : ''}${r.quality_delta.toFixed(3)}`} note="on a 0 to 1 scale" />
        </div>
      )}
      <div className="overflow-x-auto rounded-2xl border border-line bg-panel">
        <table className="w-full text-sm" data-testid="bench-table">
          <thead className="text-left text-xs uppercase tracking-wide text-muted">
            <tr>{['Arm', 'Runs', 'Total tokens', 'Tokens / incident', 'Mean time / incident', 'Cost', 'Quality', 'All four right'].map(h => <th key={h} className="px-4 py-3 font-medium">{h}</th>)}</tr>
          </thead>
          <tbody>
            {modes.map(m => { const a = data.arms[m]; return (
              <tr key={m} className="border-t border-line">
                <td className="px-4 py-3 font-medium text-white"><span className="mr-2 inline-block h-2.5 w-2.5 rounded-sm" style={{ background: COLORS[m] }} />{NAMES[m] ?? m}</td>
                <td className="px-4 py-3 tabular-nums">{a.runs}{a.errors ? ` (${a.errors} failed)` : ''}</td>
                <td className="px-4 py-3 tabular-nums">{a.total_tokens.toLocaleString()}</td>
                <td className="px-4 py-3 tabular-nums">{a.tokens_per_incident.toLocaleString()}</td>
                <td className="px-4 py-3 tabular-nums">{a.mean_wall_s.toFixed(1)} s</td>
                <td className="px-4 py-3 tabular-nums">${a.cost_usd.toFixed(4)}</td>
                <td className="px-4 py-3 tabular-nums">{a.quality.toFixed(3)}</td>
                <td className="px-4 py-3 tabular-nums">{a.all_four_right}/{a.runs}</td>
              </tr>) })}
          </tbody>
        </table>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Chart title="Tokens per incident">
          <BarChart data={perIncident}><CartesianGrid stroke="#262b37" vertical={false} /><XAxis dataKey="incident" tick={{ fill: '#8b93a7', fontSize: 10 }} tickFormatter={v => v.replace('INC-', '')} /><YAxis tick={{ fill: '#8b93a7', fontSize: 11 }} /><Tooltip {...tip} /><Legend wrapperStyle={{ fontSize: 12 }} />
            {modes.map(m => <Bar key={m} dataKey={m} name={NAMES[m]} fill={COLORS[m]} radius={[3, 3, 0, 0]} />)}</BarChart>
        </Chart>
        <Chart title="Share of decisions that match the answer key (%)">
          <BarChart data={accuracy}><CartesianGrid stroke="#262b37" vertical={false} /><XAxis dataKey="check" tick={{ fill: '#8b93a7', fontSize: 11 }} /><YAxis domain={[0, 100]} tick={{ fill: '#8b93a7', fontSize: 11 }} /><Tooltip {...tip} /><Legend wrapperStyle={{ fontSize: 12 }} />
            {modes.map(m => <Bar key={m} dataKey={m} name={NAMES[m]} fill={COLORS[m]} radius={[3, 3, 0, 0]} />)}</BarChart>
        </Chart>
      </div>
      <p className="text-xs leading-relaxed text-muted">Method: each arm runs the incidents once, in the same order, at temperature 0. "Context stuffing" pastes every runbook, the policy and all past-incident notes into each agent's prompt. "With Meko" asks Meko's context_search for the relevant items and writes each lesson back to shared memory. Time is wall-clock per incident and, for the Meko arm, includes every Meko call (search, trace writes, memory write). Cost uses ${data.price_per_million.input} per million input tokens and ${data.price_per_million.output} per million output tokens. Embedding and indexing work done inside Meko is not counted in tokens. One run per incident per arm is a small sample; see docs/METRICS.md.</p>
    </div>
  )
}

function Stat({ label, value, note, testid }: { label: string; value: string; note: string; testid?: string }) {
  return <div className="rounded-2xl border border-line bg-panel p-5"><div className="text-xs uppercase tracking-wide text-muted">{label}</div><div className="mt-1 text-4xl font-semibold text-white tabular-nums" data-testid={testid}>{value}</div><div className="mt-1 text-xs text-muted">{note}</div></div>
}
function Chart({ title, children }: { title: string; children: React.ReactElement }) {
  return <div className="rounded-2xl border border-line bg-panel p-4"><h3 className="mb-3 text-sm font-semibold text-slate-200">{title}</h3><div className="h-72"><ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer></div></div>
}
