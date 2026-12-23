import type { Step } from '../conversation'
import { AGENTS } from '../labels'

/** The orchestrator only shows while it decides: once finished, it says nothing useful. */
export function Steps({ steps }: { steps: Step[] }) {
  const visible = steps.filter((step) => step.agent !== 'orchestrator' || step.milliseconds === null)
  if (visible.length === 0) return null
  return (
    <ol className="space-y-1.5 border-l-2 border-line pl-4 text-sm text-soft">
      {visible.map((step, index) => {
        const running = step.milliseconds === null
        return (
          <li key={index} className={`flex items-baseline gap-2 ${running ? 'animate-pulse text-ink' : ''}`}>
            <span>
              {AGENTS[step.agent] ?? step.agent}
              {running && '…'}
            </span>
            {step.milliseconds !== null && (
              <span className="font-mono text-xs tabular-nums">{formatSeconds(step.milliseconds)}</span>
            )}
          </li>
        )
      })}
    </ol>
  )
}

function formatSeconds(milliseconds: number): string {
  return `${(milliseconds / 1000).toLocaleString('es', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} s`
}
