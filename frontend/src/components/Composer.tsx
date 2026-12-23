import { useState, type KeyboardEvent } from 'react'

const MAX_LENGTH = 4000

interface Props {
  busy: boolean
  discardsProposal: boolean
  onSend: (text: string) => void
}

export function Composer({ busy, discardsProposal, onSend }: Props) {
  const [text, setText] = useState('')
  const ready = !busy && text.trim() !== ''

  function submit() {
    if (!ready) return
    onSend(text.trim())
    setText('')
  }

  function onKeyDown(event: KeyboardEvent) {
    // While composing an accent or a character, Enter only confirms it.
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    submit()
  }

  return (
    <form
      className="border-t border-line bg-panel py-3"
      onSubmit={(event) => {
        event.preventDefault()
        submit()
      }}
    >
      <div className="mx-auto max-w-3xl px-4">
        {discardsProposal && (
          <p className="mb-2 text-sm text-wait">Si envías otro mensaje, la propuesta se descartará.</p>
        )}
        <div className="flex items-end gap-2">
          <textarea
            aria-label="Mensaje"
            placeholder="Pregunta por un incidente o pide un ticket"
            rows={1}
            maxLength={MAX_LENGTH}
            value={text}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={onKeyDown}
            className="field-sizing-content max-h-40 min-w-0 flex-1 resize-none rounded-md border border-line bg-canvas px-3 py-2 placeholder:text-soft"
          />
          <button
            type="submit"
            disabled={!ready}
            className="rounded-md bg-accent px-4 py-2 font-medium text-on-accent hover:opacity-90 disabled:opacity-40"
          >
            Enviar
          </button>
        </div>
      </div>
    </form>
  )
}
