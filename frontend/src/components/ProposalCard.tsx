import { useState } from 'react'
import type { Proposal } from '../api'
import { FIELDS, formatField } from '../labels'

interface Props {
  proposal: Proposal
  onAnswer: (approved: boolean, feedback?: string) => void
}

export function ProposalCard({ proposal, onAnswer }: Props) {
  const [rejecting, setRejecting] = useState(false)
  const [feedback, setFeedback] = useState('')
  const { current } = proposal
  const changes = proposal.arguments

  return (
    <section
      aria-labelledby="proposal-title"
      className="rounded-lg border border-wait-line bg-wait-wash p-5"
    >
      <p className="text-sm font-medium text-wait">Necesita tu aprobación</p>
      <h2 id="proposal-title" className="mt-0.5 text-lg font-semibold">
        {current ? `Cambiar el ticket ${current.id}` : 'Crear un ticket'}
      </h2>
      {current && !changes.title && <p className="text-soft">{current.title}</p>}

      <dl className="mt-4 space-y-3">
        {FIELDS.map(([field, label]) => {
          const value = changes[field]
          if (value === undefined) return null
          return (
            <div key={field} className="sm:grid sm:grid-cols-[7rem_1fr] sm:gap-3">
              <dt className="text-sm leading-6 text-soft">{label}</dt>
              <dd className="min-w-0 break-words whitespace-pre-wrap">
                {current && (
                  <>
                    <del className="text-soft decoration-soft/60">{formatField(field, current[field])}</del>
                    {field === 'description' ? '\n\n' : ' → '}
                  </>
                )}
                {current ? (
                  <ins className="font-medium no-underline">{formatField(field, value)}</ins>
                ) : (
                  formatField(field, value)
                )}
              </dd>
            </div>
          )
        })}
      </dl>

      {rejecting ? (
        <form
          className="mt-5"
          onSubmit={(event) => {
            event.preventDefault()
            onAnswer(false, feedback.trim() || undefined)
          }}
        >
          <label htmlFor="feedback" className="text-sm font-medium">
            Motivo del rechazo (opcional)
          </label>
          <input
            id="feedback"
            autoFocus
            maxLength={500}
            value={feedback}
            onChange={(event) => setFeedback(event.target.value)}
            className="mt-1 w-full rounded-md border border-line bg-panel px-3 py-2"
          />
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="submit" className="rounded-md bg-danger px-4 py-2 font-medium text-panel hover:opacity-90">
              Rechazar propuesta
            </button>
            <button
              type="button"
              onClick={() => setRejecting(false)}
              className="rounded-md border border-line bg-panel px-4 py-2"
            >
              Volver
            </button>
          </div>
        </form>
      ) : (
        <div className="mt-5 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onAnswer(true)}
            className="rounded-md bg-accent px-4 py-2 font-medium text-on-accent hover:opacity-90"
          >
            {current ? 'Guardar cambios' : 'Crear ticket'}
          </button>
          <button
            type="button"
            onClick={() => setRejecting(true)}
            className="rounded-md border border-line bg-panel px-4 py-2 hover:border-danger hover:text-danger"
          >
            Rechazar
          </button>
        </div>
      )}
    </section>
  )
}
