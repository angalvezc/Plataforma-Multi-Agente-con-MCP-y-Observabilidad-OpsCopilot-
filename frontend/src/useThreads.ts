import { useEffect, useState } from 'react'

export interface ThreadSummary {
  id: string
  /** First message, or empty while nothing has been sent. */
  title: string
}

interface Threads {
  list: ThreadSummary[]
  activeId: string
}

const KEY = 'opscopilot.threads'
const TITLE_LENGTH = 60

function createThread(): ThreadSummary {
  return { id: crypto.randomUUID(), title: '' }
}

function restore(): Threads {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? '') as Threads
    if (saved.list.some((thread) => thread.id === saved.activeId)) return saved
  } catch {
    // Nothing saved yet, or not readable: start again.
  }
  const first = createThread()
  return { list: [first], activeId: first.id }
}

/** The conversations live in the API; the browser only remembers which ones it has opened. */
export function useThreads() {
  const [threads, setThreads] = useState(restore)

  useEffect(() => {
    localStorage.setItem(KEY, JSON.stringify(threads))
  }, [threads])

  return {
    ...threads,
    select: (id: string) => setThreads((current) => ({ ...current, activeId: id })),
    create: () =>
      setThreads(({ list }) => {
        const thread = list.find((item) => item.title === '') ?? createThread()
        return { list: [thread, ...list.filter((item) => item !== thread)], activeId: thread.id }
      }),
    nameFromMessage: (id: string, text: string) =>
      setThreads((current) => ({
        ...current,
        list: current.list.map((thread) =>
          thread.id === id && thread.title === ''
            ? { ...thread, title: text.replace(/\s+/g, ' ').slice(0, TITLE_LENGTH) }
            : thread,
        ),
      })),
  }
}
