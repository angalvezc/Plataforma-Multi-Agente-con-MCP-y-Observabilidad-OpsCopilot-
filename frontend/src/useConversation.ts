import { useCallback, useEffect, useReducer, useRef } from 'react'
import { answerProposal, ApiError, getThread, sendMessage, type TurnEvent } from './api'
import { INITIAL, reduce } from './conversation'

const POLL_MS = 1500

export function useConversation(threadId: string) {
  const [conversation, dispatch] = useReducer(reduce, INITIAL)
  // Leaving the conversation stops following the turn, but the server finishes it anyway.
  const controller = useRef<AbortController | null>(null)

  /** Read the conversation, waiting for a turn that is still running. */
  const load = useCallback(
    async (signal: AbortSignal) => {
      try {
        while (true) {
          const thread = await getThread(threadId, signal)
          if (signal.aborted) return
          dispatch({ type: 'loaded', thread })
          if (!thread.busy) return
          await new Promise((resolve) => setTimeout(resolve, POLL_MS))
          if (signal.aborted) return
        }
      } catch (error) {
        if (!signal.aborted) dispatch({ type: 'failed', message: describe(error) })
      }
    },
    [threadId],
  )

  useEffect(() => {
    const current = new AbortController()
    controller.current = current
    void load(current.signal)
    return () => current.abort()
  }, [load])

  const follow = useCallback(
    async (text: string | null, start: (signal: AbortSignal) => AsyncIterable<TurnEvent>) => {
      const signal = controller.current?.signal
      if (!signal) return
      dispatch({ type: 'started', text })
      try {
        let last: TurnEvent['type'] | null = null
        for await (const event of start(signal)) {
          if (signal.aborted) return
          dispatch({ type: 'event', event, now: performance.now() })
          last = event.type
        }
        if (last === 'answer' || last === 'proposal' || last === 'error') dispatch({ type: 'ended' })
        else await load(signal) // The connection was cut before the turn ended.
      } catch (error) {
        if (signal.aborted) return
        if (!(error instanceof ApiError)) return load(signal)
        // The turn did not start. Recover the proposal, which may still be pending.
        const thread = await getThread(threadId, signal).catch(() => null)
        if (signal.aborted) return
        if (thread?.busy) return load(signal)
        if (thread) dispatch({ type: 'loaded', thread })
        dispatch({ type: 'failed', message: error.message })
      }
    },
    [load, threadId],
  )

  const send = useCallback(
    (text: string) => follow(text, (signal) => sendMessage(threadId, text, signal)),
    [follow, threadId],
  )

  const answer = useCallback(
    (proposalId: string, approved: boolean, feedback?: string) =>
      follow(null, (signal) =>
        answerProposal(threadId, { proposal_id: proposalId, approved, feedback }, signal),
      ),
    [follow, threadId],
  )

  return { ...conversation, send, answer }
}

function describe(error: unknown): string {
  return error instanceof ApiError ? error.message : 'No se ha podido leer la conversación.'
}
