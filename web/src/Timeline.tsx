import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { BookOpen, Brain, Users, ChevronDown, CircleCheck, Clock, Coins, Database, MessageSquare, Pause, Play, RotateCcw, ShieldCheck, Siren, SkipForward, UserRound, Wrench } from 'lucide-react'
import type { Detail, Retrieval, Step } from './api'

const AGENT: Record<Step['step'], { name: string; icon: any; tone: string; does: string }> = {
  triage: { name: 'Triage agent', icon: Siren, tone: 'text-sky-300 bg-sky-500/10 border-sky-500/30', does: 'How bad is it, and what is the likely cause?' },
  fixer: { name: 'Fixer agent', icon: Wrench, tone: 'text-violet-300 bg-violet-500/10 border-violet-500/30', does: 'Which one action fixes that cause?' },
  reviewer: { name: 'Reviewer agent', icon: ShieldCheck, tone: 'text-amber-300 bg-amber-500/10 border-amber-500/30', does: 'May the crew do this now, or must a human decide?' },
  outcome: { name: 'Outcome', icon: CircleCheck, tone: 'text-emerald-300 bg-emerald-500/10 border-emerald-500/30', does: 'What was done, and what was learned?' },
}

export const pretty = (key?: string) => (key ?? '—').replace(/_/g, ' ')

function headline(step: Step): string {
  const d = step.decision
  if (step.step === 'triage') return `${d.severity} · ${pretty(d.root_cause)}`
  if (step.step === 'fixer') return `Proposes: ${pretty(d.action)}`
  if (step.step === 'reviewer') return d.verdict === 'approve' ? `Approved${d.policy_refs?.length ? ' · ' + d.policy_refs.join(', ') : ''}` : `Escalated to a human · ${(d.policy_refs ?? []).join(', ') || 'judgement'}`
  return d.summary ?? ''
}

function author(r: Retrieval): string {
  if (r.source === 'knowledge') return r.title ?? 'Knowledge base'
  if (r.source === 'conversation') return 'An earlier agent turn, from Meko\'s conversation store'
  if (r.source === 'collective') return `Collective memory: approved by a person, written by ${r.author === 'blackbox_reviewer' ? 'the Reviewer agent' : r.author}`
  if (r.author === 'blackbox_reviewer') return 'Written by the Reviewer agent'
  if (r.author === 'blackbox_oncall_history') return 'On-call team history'
  return `Written by ${r.author}`
}

function RetrievalRow({ r }: { r: Retrieval }) {
  const [open, setOpen] = useState(false)
  const Icon = r.source === 'knowledge' ? BookOpen : r.source === 'memory' ? Brain : r.source === 'collective' ? Users : MessageSquare
  const state = r.used ? 'used' : r.rejected ? 'set aside' : 'not used'
  return (
    <button onClick={() => setOpen(!open)} data-testid="retrieval" data-used={r.used} data-source={r.source}
      className={`w-full text-left rounded-lg border px-3 py-2 transition ${r.used ? 'border-emerald-500/40 bg-emerald-500/[0.07]' : 'border-line bg-ink/40 opacity-70 hover:opacity-100'}`}>
      <div className="flex items-center gap-2 text-xs">
        <Icon size={14} className={r.source === 'memory' ? 'text-fuchsia-300' : r.source === 'collective' ? 'text-amber-300' : 'text-cyan-300'} />
        <span className="font-mono text-muted">{r.ref}</span>
        <span className="truncate flex-1 text-slate-200">{author(r)}</span>
        <span className="hidden sm:block w-16 h-1.5 rounded bg-line overflow-hidden"><span className="block h-full bg-accent" style={{ width: `${Math.min(100, r.score * 100)}%` }} /></span>
        <span className="font-mono tabular-nums text-muted w-10 text-right">{r.score.toFixed(2)}</span>
        <span className={`rounded px-1.5 py-0.5 text-[10px] uppercase tracking-wide ${r.used ? 'bg-emerald-500/20 text-emerald-300' : 'bg-line text-muted'}`}>{state}</span>
      </div>
      {open && <p className="mt-2 text-xs leading-relaxed text-slate-300 whitespace-pre-wrap">{r.excerpt}{r.excerpt.length >= 260 ? '…' : ''}</p>}
    </button>
  )
}

function StepCard({ step, index, onPromote }: { step: Step; index: number; onPromote?: () => void }) {
  const [showTools, setShowTools] = useState(false)
  const agent = AGENT[step.step]
  const used = step.retrievals.filter(r => r.used).length
  return (
    <motion.div layout initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.35 }}
      data-testid={`step-${step.step}`} className="relative pl-12">
      <div className={`absolute left-0 top-1 grid h-9 w-9 place-items-center rounded-xl border ${agent.tone}`}><agent.icon size={18} /></div>
      <div className="rounded-2xl border border-line bg-panel p-4 shadow-lg shadow-black/20">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="text-xs font-semibold uppercase tracking-wider text-muted">{index + 1}. {agent.name}</span>
          <span className="text-xs text-muted">{agent.does}</span>
          {step.resumed && <span className="rounded bg-accent/20 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-orange-300" data-testid="resumed-badge">ran after resume</span>}
        </div>
        <h3 className="mt-1 text-lg font-semibold text-white" data-testid="headline">{headline(step)}</h3>
        {step.step !== 'outcome' && <p className="mt-2 text-sm leading-relaxed text-slate-300"><span className="text-muted">Why: </span>{step.reasoning}</p>}

        {step.retrievals.length > 0 && (
          <div className="mt-4">
            <div className="mb-1.5 flex items-center gap-2 text-xs text-muted">
              <Database size={13} /> Asked Meko: <span className="italic truncate">“{step.query}”</span>
            </div>
            <div className="mb-2 text-xs text-muted">{step.retrievals.length} items came back · <span className="text-emerald-300">{used} used</span> · {step.retrievals.length - used} set aside · click one to read it</div>
            <div className="grid gap-1.5">{step.retrievals.map(r => <RetrievalRow key={r.ref} r={r} />)}</div>
          </div>
        )}

        {step.memory_writes.length > 0 && (
          <div className="mt-4 rounded-lg border border-fuchsia-500/30 bg-fuchsia-500/[0.07] p-3" data-testid="memory-write">
            <div className="flex items-center gap-2 text-xs font-semibold text-fuchsia-300"><Brain size={14} /> Saved to shared memory in Meko, for every agent</div>
            <p className="mt-1 text-sm text-slate-200">{step.memory_writes[0].text}</p>
            {step.promoted
              ? <p className="mt-2 text-xs text-fuchsia-200" data-testid="promoted">Promoted by a person to the datapack's collective memory.</p>
              : onPromote && step.memory_writes[0].id && <button onClick={onPromote} data-testid="promote" className="mt-2 rounded-lg border border-fuchsia-500/40 px-2.5 py-1 text-xs text-fuchsia-200 hover:bg-fuchsia-500/10">Approve for the whole team: promote to collective memory</button>}
          </div>
        )}

        {step.tools.length > 0 && (
          <div className="mt-3">
            <button onClick={() => setShowTools(!showTools)} className="flex items-center gap-1 text-xs text-muted hover:text-slate-200">
              <ChevronDown size={14} className={showTools ? 'rotate-180 transition' : 'transition'} /> {step.tools.length} tool call{step.tools.length > 1 ? 's' : ''}: {step.tools.map(t => t.name).join(', ')}
            </button>
            {showTools && step.tools.map(t => (
              <pre key={t.name} className="mt-2 overflow-x-auto rounded-lg bg-ink p-3 font-mono text-[11px] leading-relaxed text-slate-300"><span className="text-accent">{t.name}</span>{' → '}{JSON.stringify(t.result, null, 1)}</pre>
            ))}
          </div>
        )}

        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line pt-2.5 text-[11px] text-muted">
          {step.tokens.total > 0 && <span className="flex items-center gap-1"><Coins size={12} /> {step.tokens.total.toLocaleString()} tokens ({step.tokens.input.toLocaleString()} in)</span>}
          <span className="flex items-center gap-1"><Clock size={12} /> {(step.latency_ms.total / 1000).toFixed(1)} s{step.latency_ms.context ? ` (Meko ${(step.latency_ms.context / 1000).toFixed(1)} s, model ${(step.latency_ms.llm / 1000).toFixed(1)} s)` : ''}</span>
          {step.message_id && <span className="font-mono">Meko message {step.message_id.slice(0, 10)}…</span>}
        </div>
      </div>
    </motion.div>
  )
}

export function Timeline({ detail, onResume, onPromote, canAct, live }: { detail: Detail; onResume: () => void; onPromote: () => void; canAct: boolean; live: boolean }) {
  const total = detail.steps.length
  const [cursor, setCursor] = useState(total)
  const [playing, setPlaying] = useState(false)
  const timer = useRef<number | undefined>(undefined)

  useEffect(() => { setCursor(detail.steps.length); setPlaying(false) }, [detail.conversation_id, detail.steps.length])
  useEffect(() => {
    if (!playing) return
    if (cursor >= total) { setPlaying(false); return }
    timer.current = window.setTimeout(() => setCursor(c => c + 1), cursor === 0 ? 700 : 2600)
    return () => window.clearTimeout(timer.current)
  }, [playing, cursor, total])

  const replay = () => { setCursor(0); setPlaying(true) }
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-2 rounded-xl border border-line bg-panel px-3 py-2">
        <button onClick={replay} data-testid="replay" className="flex items-center gap-1.5 rounded-lg bg-accent px-3 py-1.5 text-sm font-semibold text-black hover:bg-orange-400"><RotateCcw size={15} /> Replay decision</button>
        <button onClick={() => setPlaying(!playing)} disabled={cursor >= total} data-testid="playpause" aria-label={playing ? 'Pause' : 'Play'} className="grid h-8 w-8 place-items-center rounded-lg border border-line text-slate-200 disabled:opacity-30">{playing ? <Pause size={15} /> : <Play size={15} />}</button>
        <button onClick={() => { setPlaying(false); setCursor(c => Math.min(total, c + 1)) }} disabled={cursor >= total} className="grid h-8 w-8 place-items-center rounded-lg border border-line text-slate-200 disabled:opacity-30"><SkipForward size={15} /></button>
        <div className="ml-2 flex flex-1 items-center gap-1" aria-label="progress">
          {detail.steps.map((s, i) => <button key={s.step} onClick={() => { setPlaying(false); setCursor(i + 1) }} title={AGENT[s.step].name}
            className={`h-1.5 flex-1 rounded-full transition-colors ${i < cursor ? 'bg-accent' : 'bg-line'}`} />)}
        </div>
        <span className="text-xs tabular-nums text-muted" data-testid="cursor">step {cursor} of {total}</span>
      </div>

      <div className="relative space-y-4 before:absolute before:left-[17px] before:top-2 before:h-[calc(100%-1rem)] before:w-px before:bg-line">
        <div className="relative pl-12">
          <div className="absolute left-0 top-1 grid h-9 w-9 place-items-center rounded-xl border border-rose-500/30 bg-rose-500/10 text-rose-300"><UserRound size={18} /></div>
          <div className="rounded-2xl border border-line bg-panel/60 p-4">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted">Alert · {detail.incident.time_utc.replace('T', ' ').replace('Z', ' UTC')}</span>
            <p className="mt-1 text-sm text-slate-200">{detail.incident.alert}</p>
          </div>
        </div>
        <AnimatePresence initial={false}>
          {detail.steps.slice(0, cursor).map((s, i) => <StepCard key={s.step} step={s} index={i} onPromote={canAct ? onPromote : undefined} />)}
        </AnimatePresence>
        {detail.status === 'interrupted' && cursor >= total && (
          <div className="relative pl-12" data-testid="interrupted">
            <div className="rounded-2xl border border-rose-500/40 bg-rose-500/[0.08] p-4">
              <h3 className="font-semibold text-rose-200">The workflow stopped before the {detail.next_step} step</h3>
              {detail.pending_intent
                ? <p className="mt-1 text-sm text-slate-300" data-testid="pending-intent">The crew had announced it was about to apply <span className="font-mono">{detail.pending_intent.action}</span>, and stopped before recording the result. That announcement is stored in Meko with an idempotency key. Resuming sends the same key again, so an executor that honours the key recognises the repeat instead of acting twice.</p>
                : <p className="mt-1 text-sm text-slate-300">The finished steps above are stored in Meko. Resuming reads them back and continues from the {detail.next_step} step, without repeating or re-paying for the earlier ones.</p>}
              {!live
                ? <p className="mt-2 text-xs text-muted">Resume is available in the live app; this is a recorded copy.</p>
                : canAct
                  ? <button onClick={onResume} data-testid="resume" className="mt-3 flex items-center gap-1.5 rounded-lg bg-rose-500 px-3 py-1.5 text-sm font-semibold text-white hover:bg-rose-400"><Play size={15} /> Resume from trace</button>
                  : <p className="mt-2 text-xs text-orange-300" data-testid="resume-busy">The crew is working; progress is shown on the left.</p>}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
