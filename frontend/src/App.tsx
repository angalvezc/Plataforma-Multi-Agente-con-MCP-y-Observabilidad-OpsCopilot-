import { useState } from 'react'
import { ConversationView } from './components/ConversationView'
import { Sidebar } from './components/Sidebar'
import { useThreads } from './useThreads'

export function App() {
  const { list, activeId, select, create, nameFromMessage } = useThreads()
  const [menuOpen, setMenuOpen] = useState(false)

  return (
    <div className="flex h-full">
      <Sidebar
        threads={list}
        activeId={activeId}
        open={menuOpen}
        onSelect={(id) => {
          select(id)
          setMenuOpen(false)
        }}
        onCreate={() => {
          create()
          setMenuOpen(false)
        }}
        onClose={() => setMenuOpen(false)}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-line bg-panel px-4 py-2 md:hidden">
          <button
            type="button"
            className="rounded-md border border-line px-3 py-1.5 text-sm"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen(true)}
          >
            Conversaciones
          </button>
          <span className="font-semibold">OpsCopilot</span>
        </header>
        {/* The key gives each conversation its own state. */}
        <ConversationView
          key={activeId}
          threadId={activeId}
          onMessage={(text) => nameFromMessage(activeId, text)}
        />
      </div>
    </div>
  )
}
