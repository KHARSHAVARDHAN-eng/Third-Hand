import { useCallback, useEffect } from 'react'
import { useConversation } from '@elevenlabs/react'
import { Scene } from './components/Scene'
import { Panel } from './components/Panel'
import { clientTools } from './clientTools'
import { useScene } from './store'
import { MACHINES, MACHINE_IDS } from './machines'

export default function App() {
  const push = useScene((s) => s.push)
  const machine = useScene((s) => s.machine)

  const conversation = useConversation({
    clientTools,
    onConnect: ({ conversationId }) => {
      push({ role: 'tool', text: `connected  ${conversationId.slice(0, 8)}`, ts: Date.now() })
    },
    onDisconnect: (d) => {
      push({ role: 'tool', text: `disconnected (${d.reason})`, ts: Date.now() })
    },
    onMessage: ({ message, role }) => {
      if (!message) return
      push({ role: role === 'user' ? 'user' : 'agent', text: message, ts: Date.now() })
    },
    // shows SERVER (webhook) tool calls in the live feed - great on stage
    onAgentToolRequest: (t: any) => {
      const name = t?.tool_name ?? t?.name
      if (name) push({ role: 'tool', text: `-> ${name}()`, ts: Date.now() })
    },
    onError: (message) => {
      console.error('[eleven]', message)
      push({ role: 'tool', text: `error: ${message}`, ts: Date.now() })
    },
  })

  const connected = conversation.status === 'connected'
  const speaking = conversation.isSpeaking

  const start = useCallback(async () => {
    try {
      await navigator.mediaDevices.getUserMedia({ audio: true })
      const r = await fetch('/api/token')
      if (!r.ok) throw new Error(await r.text())
      const { token } = await r.json()
      conversation.startSession({ conversationToken: token, connectionType: 'webrtc' })
    } catch (e: any) {
      console.error(e)
      push({ role: 'tool', text: `could not start: ${e?.message ?? e}`, ts: Date.now() })
    }
  }, [conversation, push])

  const stop = useCallback(() => {
    conversation.endSession()
    useScene.getState().reset()
  }, [conversation])

  // Manual switch, for when you want to set the stage before you start talking.
  // The agent can also do this itself via the switch_machine tool.
  const pickMachine = useCallback((id: string) => {
    clientTools.switch_machine({ machine: id })
  }, [])

  // spacebar toggles the session. One less thing to click on stage.
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (e.code === 'Space' && e.target === document.body) {
        e.preventDefault()
        connected ? stop() : start()
      }
    }
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [connected, start, stop])

  return (
    <div className="app">
      <header className="bar">
        <div className="brand">
          <span className="logo" />
          <div>
            <h1>Third Hand</h1>
            <p>a voice agent that can see what you are looking at</p>
          </div>
        </div>

        <div className="machines">
          {MACHINE_IDS.map((id) => (
            <button
              key={id}
              className={`chip ${machine.id === id ? 'on' : ''}`}
              onClick={() => pickMachine(id)}
            >
              {MACHINES[id].name}
            </button>
          ))}
        </div>

        <div className="controls">
          <span className={`dot ${connected ? (speaking ? 'speaking' : 'live') : ''}`} />
          <span className="status">
            {connected ? (speaking ? 'agent speaking' : 'listening') : conversation.status}
          </span>
          <button className={connected ? 'btn stop' : 'btn go'} onClick={connected ? stop : start}>
            {connected ? 'End session' : 'Start session'}
          </button>
        </div>
      </header>

      <main className="main">
        <div className="viewport">
          <Scene />
          <div className="machine-name">
            <b>{machine.name}</b>
            <span>{machine.subtitle}</span>
          </div>
          <div className="hint">drag to orbit &middot; hover a part, then ask &ldquo;what is this?&rdquo;</div>
        </div>
        <Panel />
      </main>
    </div>
  )
}
