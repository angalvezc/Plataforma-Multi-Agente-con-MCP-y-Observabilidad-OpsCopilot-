import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Proposal, Thread, Ticket } from './api'
import { App } from './App'

const TICKET: Ticket = {
  id: 2,
  title: 'Añadir índice',
  description: 'Crear el índice.',
  priority: 'low',
  status: 'open',
  incident_id: 4,
  created_at: '2026-12-20T10:00:00Z',
  updated_at: '2026-12-20T10:00:00Z',
}
const UPDATE: Proposal = {
  id: 'p1',
  action: 'update_ticket',
  arguments: { ticket_id: 2, status: 'closed' },
  current: TICKET,
}
const EMPTY: Thread = { messages: [], proposal: null, busy: false }

type Reply = Response | Error
let threads: Thread[]
let turns: Reply[]
let sent: { url: string; body: unknown }[]

/** GET answers with the threads in order, repeating the last. POST consumes the turns. */
beforeEach(() => {
  threads = [EMPTY]
  turns = []
  sent = []
  vi.stubGlobal('fetch', async (url: string, init: RequestInit) => {
    if (init.method !== 'POST') {
      return Response.json(threads.length > 1 ? threads.shift() : threads[0])
    }
    sent.push({ url, body: JSON.parse(init.body as string) })
    const reply = turns.shift()!
    if (reply instanceof Error) throw reply
    return reply
  })
})
afterEach(() => vi.unstubAllGlobals())

function stream(...events: [string, unknown][]): Response {
  return new Response(events.map(([type, data]) => `event: ${type}\ndata: ${JSON.stringify(data)}\n\n`).join(''))
}

async function write(text: string) {
  const user = userEvent.setup()
  await screen.findByText('¿Qué está pasando?')
  await user.type(screen.getByLabelText('Mensaje'), `${text}{Enter}`)
  return user
}

test('shows progress, answer and the conversation title', async () => {
  turns = [
    stream(
      ['step', { agent: 'orchestrator', status: 'started' }],
      ['step', { agent: 'orchestrator', status: 'finished' }],
      ['step', { agent: 'incidents_agent', status: 'started' }],
      ['step', { agent: 'incidents_agent', status: 'finished' }],
      ['answer', { text: 'Hay **uno** ![x](http://evil.example/leak)' }],
    ),
  ]
  render(<App />)
  await write('¿Qué pasa?')
  expect((await screen.findByText('uno')).tagName).toBe('STRONG')
  expect(screen.getByText('Consultando incidentes')).toBeTruthy()
  expect(screen.queryByText(/Decidiendo/)).toBeNull()
  expect(within(screen.getByRole('log')).queryByRole('img')).toBeNull()
  expect(within(screen.getByRole('navigation')).getByText('¿Qué pasa?')).toBeTruthy()
  expect(sent[0].body).toEqual({ text: '¿Qué pasa?' })
})

test('approves exactly the proposal on screen', async () => {
  turns = [
    stream(['proposal', UPDATE]),
    stream(['ticket_saved', { ticket: { ...TICKET, status: 'closed' } }], ['answer', { text: 'Cerrado.' }]),
  ]
  render(<App />)
  const user = await write('Cierra el 2')
  const card = await screen.findByRole('region', { name: 'Cambiar el ticket 2' })
  expect(within(card).getByText('Abierto').tagName).toBe('DEL')
  expect(within(card).getByText('Cerrado').tagName).toBe('INS')
  expect(within(card).queryByText('Prioridad')).toBeNull()

  await user.click(within(card).getByRole('button', { name: 'Guardar cambios' }))
  expect(await screen.findByText('Cerrado.')).toBeTruthy()
  expect(screen.getByText('Ticket 2 guardado:')).toBeTruthy()
  expect(screen.queryByRole('region')).toBeNull()
  expect(sent[1].url).toMatch(/\/approval$/)
  expect(sent[1].body).toEqual({ proposal_id: 'p1', approved: true })
})

test('rejects with a reason', async () => {
  threads = [{ ...EMPTY, proposal: UPDATE }]
  turns = [stream(['answer', { text: 'Vale.' }])]
  render(<App />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Rechazar' }))
  await user.type(screen.getByLabelText(/Motivo/), 'Duplicado')
  await user.click(screen.getByRole('button', { name: 'Rechazar propuesta' }))
  expect(await screen.findByText('Vale.')).toBeTruthy()
  expect(sent[0].body).toEqual({ proposal_id: 'p1', approved: false, feedback: 'Duplicado' })
})

test('explains that the API is not running and lets the user try again', async () => {
  turns = [new Response('', { status: 500 }), stream(['answer', { text: 'Ya.' }])]
  render(<App />)
  const user = await write('Hola')
  expect((await screen.findByRole('alert')).textContent).toContain('No se puede conectar con la API')
  await user.type(screen.getByLabelText('Mensaje'), 'Otra vez{Enter}')
  expect(await screen.findByText('Ya.')).toBeTruthy()
})

test('recovers the answer when the connection is cut during a turn', async () => {
  const finished: Thread = {
    messages: [
      { role: 'user', text: 'Hola' },
      { role: 'assistant', text: 'Respuesta recuperada' },
    ],
    proposal: null,
    busy: false,
  }
  threads = [EMPTY, { ...EMPTY, busy: true }, finished]
  turns = [stream(['step', { agent: 'docs_agent', status: 'started' }])]
  render(<App />)
  await write('Hola')
  await waitFor(() => expect(screen.getByText('Respuesta recuperada')).toBeTruthy(), { timeout: 4000 })
  expect(screen.queryByText(/sigue trabajando/)).toBeNull()
})

test('does not send while a turn is running', async () => {
  turns = [new Response(new ReadableStream())]
  render(<App />)
  const user = await write('Uno')
  await user.type(screen.getByLabelText('Mensaje'), 'Dos{Enter}')
  expect(sent).toHaveLength(1)
  expect(screen.getByRole('button', { name: 'Enviar' })).toHaveProperty('disabled', true)
})
