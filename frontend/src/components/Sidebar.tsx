import type { ThreadSummary } from '../useThreads'

interface Props {
  threads: ThreadSummary[]
  activeId: string
  /** Only matters on small screens, where the list is a drawer. */
  open: boolean
  onSelect: (id: string) => void
  onCreate: () => void
  onClose: () => void
}

export function Sidebar({ threads, activeId, open, onSelect, onCreate, onClose }: Props) {
  return (
    <>
      {open && <div className="fixed inset-0 z-10 bg-black/40 md:hidden" onClick={onClose} />}
      <aside
        className={`${open ? 'flex' : 'hidden'} fixed inset-y-0 left-0 z-20 w-72 flex-col border-r border-line bg-panel md:static md:flex md:w-64`}
      >
        <div className="flex items-center gap-2.5 px-4 pt-5 pb-4">
          <img src="/favicon.svg" alt="" className="size-7" />
          <span className="text-lg font-semibold tracking-tight">OpsCopilot</span>
        </div>
        <button
          type="button"
          onClick={onCreate}
          className="mx-3 rounded-md border border-line px-3 py-2 text-left text-sm font-medium hover:border-accent hover:text-accent"
        >
          Nueva conversación
        </button>
        <nav aria-label="Conversaciones" className="mt-4 min-h-0 flex-1 overflow-y-auto px-3 pb-4">
          <ul className="space-y-0.5">
            {threads.map((thread) => (
              <li key={thread.id}>
                <button
                  type="button"
                  onClick={() => onSelect(thread.id)}
                  aria-current={thread.id === activeId ? 'page' : undefined}
                  className={`w-full truncate rounded-md px-3 py-2 text-left text-sm ${
                    thread.id === activeId ? 'bg-accent-wash text-ink' : 'text-soft hover:text-ink'
                  }`}
                >
                  {thread.title || 'Sin mensajes'}
                </button>
              </li>
            ))}
          </ul>
        </nav>
      </aside>
    </>
  )
}
