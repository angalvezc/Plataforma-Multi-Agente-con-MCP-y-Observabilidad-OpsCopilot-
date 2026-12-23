import { readEvents } from './sse'

export type Priority = 'low' | 'medium' | 'high' | 'urgent'
export type TicketStatus = 'open' | 'in_progress' | 'closed'

export interface TicketFields {
  title: string
  description: string
  priority: Priority
  status: TicketStatus
  incident_id: number | null
}

export interface Ticket extends TicketFields {
  id: number
  created_at: string
  updated_at: string
}

export interface Proposal {
  id: string
  action: 'create_ticket' | 'update_ticket'
  arguments: Partial<TicketFields> & { ticket_id?: number }
  /** The ticket as it is now, when the proposal changes one. */
  current: Ticket | null
}

export interface Thread {
  messages: { role: 'user' | 'assistant'; text: string }[]
  proposal: Proposal | null
  busy: boolean
}

export type TurnEvent =
  | { type: 'step'; data: { agent: string; status: 'started' | 'finished' } }
  | { type: 'ticket_saved'; data: { ticket: Ticket } }
  | { type: 'proposal'; data: Proposal }
  | { type: 'answer'; data: { text: string } }
  | { type: 'error'; data: { message: string } }

/** The API answered with an error, so the turn did not start. */
export class ApiError extends Error {}

const OFFLINE = 'No se puede conectar con la API. Comprueba que el servidor está en marcha.'

async function request(path: string, init: RequestInit): Promise<Response> {
  let response: Response
  try {
    response = await fetch(`/api/threads/${path}`, init)
  } catch (error) {
    if (init.signal?.aborted) throw error
    throw new ApiError(OFFLINE)
  }
  if (response.ok) return response
  const body: unknown = await response.json().catch(() => null)
  const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : null
  if (typeof detail === 'string') throw new ApiError(detail)
  // Without a JSON body, the error comes from the proxy: the API is not running.
  throw new ApiError(body ? `La API rechazó la petición (${response.status}).` : OFFLINE)
}

async function* postTurn(path: string, body: object, signal: AbortSignal) {
  const response = await request(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  if (response.body) yield* readEvents(response.body) as AsyncGenerator<TurnEvent>
}

export async function getThread(threadId: string, signal: AbortSignal): Promise<Thread> {
  return (await request(threadId, { signal })).json()
}

export function sendMessage(threadId: string, text: string, signal: AbortSignal) {
  return postTurn(`${threadId}/messages`, { text }, signal)
}

export function answerProposal(
  threadId: string,
  answer: { proposal_id: string; approved: boolean; feedback?: string },
  signal: AbortSignal,
) {
  return postTurn(`${threadId}/approval`, answer, signal)
}
