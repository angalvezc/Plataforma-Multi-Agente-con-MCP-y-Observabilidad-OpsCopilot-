import type { Proposal, Thread, Ticket, TurnEvent } from './api'

export interface Step {
  agent: string
  startedAt: number
  /** Null while it is running. */
  milliseconds: number | null
}

export type Item =
  | { kind: 'user' | 'assistant' | 'error'; text: string }
  | { kind: 'steps'; steps: Step[] }
  | { kind: 'saved'; ticket: Ticket }

export interface Conversation {
  items: Item[]
  proposal: Proposal | null
  /** recovering: the server is finishing a turn that this page is not following. */
  status: 'loading' | 'idle' | 'running' | 'recovering'
}

export type Action =
  | { type: 'loaded'; thread: Thread }
  | { type: 'started'; text: string | null }
  | { type: 'event'; event: TurnEvent; now: number }
  | { type: 'ended' }
  | { type: 'failed'; message: string }

export const INITIAL: Conversation = { items: [], proposal: null, status: 'loading' }

export function reduce(state: Conversation, action: Action): Conversation {
  switch (action.type) {
    case 'loaded':
      return {
        items: action.thread.messages.map(({ role, text }) => ({ kind: role, text })),
        proposal: action.thread.busy ? null : action.thread.proposal,
        status: action.thread.busy ? 'recovering' : 'idle',
      }
    case 'started':
      return {
        items: action.text === null ? state.items : [...state.items, { kind: 'user', text: action.text }],
        proposal: null,
        status: 'running',
      }
    case 'event':
      return applyEvent(state, action.event, action.now)
    case 'ended':
      return { ...state, items: state.items.flatMap(dropUnfinished), status: 'idle' }
    case 'failed':
      return {
        ...state,
        items: [...state.items.flatMap(dropUnfinished), { kind: 'error', text: action.message }],
        status: 'idle',
      }
  }
}

function applyEvent(state: Conversation, event: TurnEvent, now: number): Conversation {
  const add = (item: Item): Conversation => ({ ...state, items: [...state.items, item] })
  switch (event.type) {
    case 'step':
      return { ...state, items: applyStep(state.items, event.data, now) }
    case 'ticket_saved':
      return add({ kind: 'saved', ticket: event.data.ticket })
    case 'proposal':
      return { ...state, proposal: event.data }
    case 'answer':
      return add({ kind: 'assistant', text: event.data.text })
    case 'error':
      return add({ kind: 'error', text: event.data.message })
    default:
      return state // An event added to the API later.
  }
}

function applyStep(items: Item[], step: { agent: string; status: string }, now: number): Item[] {
  const last = items.at(-1)
  const steps = last?.kind === 'steps' ? last.steps : []
  if (step.status === 'started') {
    const added: Step = { agent: step.agent, startedAt: now, milliseconds: null }
    const rest = last?.kind === 'steps' ? items.slice(0, -1) : items
    return [...rest, { kind: 'steps', steps: [...steps, added] }]
  }
  const index = steps.findLastIndex((s) => s.agent === step.agent && s.milliseconds === null)
  if (index < 0) return items
  const finished = steps.with(index, { ...steps[index], milliseconds: now - steps[index].startedAt })
  return [...items.slice(0, -1), { kind: 'steps', steps: finished }]
}

/** A turn that breaks must not leave steps that look as if they were still running. */
function dropUnfinished(item: Item): Item[] {
  if (item.kind !== 'steps') return [item]
  const steps = item.steps.filter((step) => step.milliseconds !== null)
  return steps.length > 0 ? [{ kind: 'steps', steps }] : []
}
