// One data layer for two builds: the live app talks to the API, the static
// build reads the same shapes from recorded JSON files under ./snapshot.
export const STATIC = import.meta.env.MODE === 'static'
const snap = (name: string) => `${import.meta.env.BASE_URL}snapshot/${name}`

export type Retrieval = { ref: string; source: 'knowledge' | 'memory' | 'conversation' | 'collective'; id?: string; title?: string; author?: string
  score: number; excerpt: string; used: boolean; rejected: boolean; kind?: string }
export type Step = { step: 'triage' | 'fixer' | 'reviewer' | 'outcome'; actor: string; decision: Record<string, any>; reasoning: string
  plan: string[]; input: string; query: string | null; retrievals: Retrieval[]; match_quality?: string | null
  tools: { name: string; result: any }[]; tokens: { input: number; output: number; total: number }
  latency_ms: { context: number; llm: number; total: number }; memory_writes: { id: string | null; text: string }[]
  resumed?: boolean; promoted?: boolean; message_id?: string; at?: string }
export type Brief = { conversation_id: string; incident: { id: string; service: string; alert: string; time_utc: string }
  status: string; decisions: Record<string, any>; tokens: number; latency_ms: number; steps_done: number; next_step: string | null; started_at?: string }
export type Detail = Brief & { steps: Step[]; explanation: { title: string; who: string; text: string; step?: string }[]; report_hash?: string
  pending_intent?: { action: string; idempotency_key: string } | null }
export type Meta = { live: boolean; fake: boolean; model: string; datapack_id: string; recorded_at?: string
  datapack?: Record<string, any>; actions: Record<string, string> }
export type Arm = { runs: number; errors: number; total_tokens: number; tokens_per_incident: number; input_tokens_per_incident: number
  mean_wall_s: number; median_wall_s: number; cost_usd: number; cost_per_incident_usd: number; quality: number
  accuracy: Record<string, number>; all_four_right: number; stalled_s?: number; rate_limited_s?: number }
export type Spread = { mean: number; sd: number; min: number; max: number; values: number[] }
export type Bench = { generated_at: string; model: string; incidents: number; reps: number; scenario: string
  arms: Record<string, Arm>; spread: Record<string, Record<string, Spread>>; rows: any[]
  reduction?: { total_tokens_factor: number; input_tokens_factor: number; total_tokens_saved_pct: number; cost_factor: number | null
    quality_delta: number; factor_by_rep: Spread | null }
  knowledge_base?: { documents: number; runbooks: number; approx_tokens: number | null }
  price_per_million: { input: number; output: number; source?: string }
  large?: Bench; history?: { file: string; generated_at: string; incidents: number; arms: Record<string, any>; reduction: any }[] }

async function get<T>(live: string, recorded: string): Promise<T> {
  const response = await fetch(STATIC ? snap(recorded) : live)
  if (!response.ok) throw new Error((await response.json().catch(() => null))?.detail ?? `HTTP ${response.status}`)
  return response.json()
}
async function post<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  if (!response.ok) throw new Error((await response.json().catch(() => null))?.detail ?? `HTTP ${response.status}`)
  return response.json()
}

export const api = {
  meta: () => get<Meta>('/api/meta', 'meta.json'),
  incidents: () => get<{ incidents: Brief[] }>('/api/incidents', 'incidents.json').then(r => r.incidents),
  incident: (id: string, fresh = false) => get<Detail>(`/api/incidents/${id}${fresh ? '?fresh=true' : ''}`, `incident-${id}.json`),
  report: (id: string) => fetch(STATIC ? snap(`report-${id}.md`) : `/api/incidents/${id}/report`).then(r => r.text()),
  scenarios: () => get<{ scenarios: Brief['incident'][] }>('/api/scenarios', 'scenarios.json').then(r => r.scenarios),
  bench: () => get<Bench>('/api/bench', 'bench.json'),
  health: () => get<any>('/api/context-health', 'health.json'),
  run: (incident_id: string, fail_at: string | null) => post<{ run_id: string }>('/api/run', { incident_id, fail_at }),
  resume: (conversation_id: string) => post<{ run_id: string }>('/api/resume', { conversation_id }),
  promote: (conversation_id: string) => post<{ promoted: string[] }>('/api/promote', { conversation_id }),
  runStatus: (id: string) => get<any>(`/api/runs/${id}`, ''),
}
