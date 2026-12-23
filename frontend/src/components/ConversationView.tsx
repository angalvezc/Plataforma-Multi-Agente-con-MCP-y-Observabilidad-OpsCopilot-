import { useEffect, useRef } from 'react'
import type { Item } from '../conversation'
import { useConversation } from '../useConversation'
import { Answer } from './Answer'
import { Composer } from './Composer'
import { ProposalCard } from './ProposalCard'
import { Steps } from './Steps'

const EXAMPLES = [
  '¿Qué incidentes críticos hay abiertos?',
  '¿Qué pasa con payments-api y cómo lo soluciono?',
  '¿Qué tickets hay pendientes?',
]

interface Props {
  threadId: string
  onMessage: (text: string) => void
}

export function ConversationView({ threadId, onMessage }: Props) {
  const { items, proposal, status, send, answer } = useConversation(threadId)
  const end = useRef<HTMLDivElement>(null)

  useEffect(() => {
    end.current?.scrollIntoView({ block: 'end' })
  }, [items, proposal])

  function submit(text: string) {
    onMessage(text)
    void send(text)
  }

  return (
    <main className="flex min-h-0 flex-1 flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex min-h-full max-w-3xl flex-col gap-5 px-4 py-8">
          {status === 'loading' && <p className="text-soft">Cargando la conversación…</p>}
          {status === 'idle' && items.length === 0 && <Welcome onPick={submit} />}
          <div role="log" aria-label="Mensajes" className="flex flex-col gap-5">
            {items.map((item, index) => (
              <ItemView key={index} item={item} />
            ))}
          </div>
          {status === 'recovering' && (
            <p role="status" className="text-sm text-soft">
              El asistente sigue trabajando en tu mensaje…
            </p>
          )}
          {proposal && (
            <ProposalCard
              key={proposal.id}
              proposal={proposal}
              onAnswer={(approved, feedback) => void answer(proposal.id, approved, feedback)}
            />
          )}
          <div ref={end} />
        </div>
      </div>
      <Composer busy={status !== 'idle'} discardsProposal={proposal !== null} onSend={submit} />
    </main>
  )
}

function ItemView({ item }: { item: Item }) {
  switch (item.kind) {
    case 'user':
      return (
        <p className="max-w-[85%] self-end rounded-lg rounded-br-sm bg-accent px-4 py-2.5 break-words whitespace-pre-wrap text-on-accent">
          {item.text}
        </p>
      )
    case 'assistant':
      return <Answer text={item.text} />
    case 'steps':
      return <Steps steps={item.steps} />
    case 'saved':
      return (
        <p className="self-start rounded-md bg-accent-wash px-3 py-2 text-sm">
          <strong className="font-semibold">Ticket {item.ticket.id} guardado:</strong> {item.ticket.title}
        </p>
      )
    case 'error':
      return (
        <p role="alert" className="rounded-md bg-danger-wash px-3 py-2 text-sm text-danger">
          {item.text}
        </p>
      )
  }
}

function Welcome({ onPick }: { onPick: (text: string) => void }) {
  return (
    <section className="my-auto">
      <h1 className="text-2xl font-semibold tracking-tight">¿Qué está pasando?</h1>
      <p className="mt-2 max-w-prose text-soft">
        Consulto incidentes, documentación y tickets. Antes de guardar un ticket, siempre te pediré
        que lo apruebes.
      </p>
      <ul className="mt-6 divide-y divide-line border-y border-line">
        {EXAMPLES.map((example) => (
          <li key={example}>
            <button type="button" onClick={() => onPick(example)} className="w-full py-3 text-left hover:text-accent">
              {example}
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
