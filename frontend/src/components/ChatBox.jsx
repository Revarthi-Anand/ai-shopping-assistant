import { useState, useRef, useEffect } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { API_URL } from '../config'
import PickCards from './PickCards'

const EXAMPLES = [
  'Suggest something for me',
  'Best earbuds under 1500 for daily commute',
  'Compare the Trek backpack and the Laptop Backpack 25L',
  'Does the boAt Airdopes have water resistance?',
]
const FOLLOW_UPS = ['Show me a cheaper one', 'Show me other options', 'Compare these products']
const STAGES = [
  'Understanding your request...',
  'Searching products...',
  'Choosing the best pick...',
]

export default function ChatBox({ user }) {
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      text: "Hi! I'm your AI shopping assistant. Tell me what you're looking for, and mention a budget if you have one.",
    },
  ])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [stage, setStage] = useState(0)
  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading, stage])

  useEffect(() => {
    if (!loading) {
      setStage(0)
      return
    }
    const timer = setInterval(() => setStage((s) => Math.min(s + 1, STAGES.length - 1)), 1800)
    return () => clearInterval(timer)
  }, [loading])

  async function sendMessage(text) {
    const question = text.trim()
    if (!question || loading) return

    setMessages((prev) => [...prev, { role: 'user', text: question }])
    setInput('')
    setLoading(true)

    try {
      const res = await fetch(`${API_URL}/ask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, user_id: user?.user_id || null }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Something went wrong. Please try again.')

      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: data.answer,
          agent: data.agent,
          sources: data.sources,
          filters: data.filters,
          personalized: data.personalized,
          picks: data.picks,
          verification: data.verification,
          mode: data.mode,
          timings: data.timings,
          forUser: user?.name,
        },
      ])
    } catch (err) {
      setMessages((prev) => [...prev, { role: 'assistant', text: err.message, isError: true }])
    } finally {
      setLoading(false)
    }
  }

  function handleSubmit(e) {
    e.preventDefault()
    sendMessage(input)
  }

  return (
    <div className="bg-white rounded-xl shadow flex flex-col h-[520px]">
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {messages.map((m, i) => (
          <div key={i} className={m.role === 'user' ? 'flex justify-end' : 'flex justify-start'}>
            <div
              className={`max-w-[90%] rounded-2xl px-4 py-3 text-sm ${
                m.role === 'user'
                  ? 'bg-indigo-600 text-white'
                  : m.isError
                  ? 'bg-red-50 text-red-700'
                  : 'bg-gray-100 text-gray-800'
              }`}
            >
              {(m.agent || m.personalized) && (
                <div className="flex flex-wrap gap-2 mb-2">
                  {m.agent && (
                    <span className="inline-block text-xs font-semibold text-indigo-700 bg-indigo-100 rounded-full px-2 py-0.5">
                      {m.agent}
                    </span>
                  )}
                  {m.personalized && (
                    <span className="inline-block text-xs font-semibold text-emerald-700 bg-emerald-100 rounded-full px-2 py-0.5">
                      Personalized for {m.forUser}
                    </span>
                  )}
                </div>
              )}

              {m.role === 'assistant' ? (
                <div className="markdown">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.text}</ReactMarkdown>
                </div>
              ) : (
                m.text
              )}

                            {m.picks && <PickCards picks={m.picks} verification={m.verification} />}

              {m.filters?.max_price && (
                <p className="mt-2 text-xs text-gray-500">
                  Budget filter applied: up to Rs {m.filters.max_price}
                </p>
              )}
              {m.mode === 'live' ? (
                <p className="mt-1 text-xs text-emerald-700">
                  Live results from Google Shopping (India)
                </p>
              ) : (
                m.sources?.length > 0 && (
                  <p className="mt-1 text-xs text-gray-500">Searched: {m.sources.join(', ')}</p>
                )
              )}
              {m.timings?.total != null && (
                <p className="mt-1 text-xs text-gray-400">Answered in {m.timings.total}s</p>
              )}
            </div>
          </div>
        ))}

        {loading && <p className="text-sm text-gray-500">{STAGES[stage]}</p>}
        <div ref={bottomRef} />
      </div>

      <div className="border-t p-3">
        {messages.length === 1 && (
          <div className="flex flex-wrap gap-2 mb-3">
            {EXAMPLES.map((ex) => (
              <button
                key={ex}
                onClick={() => sendMessage(ex)}
                className="text-xs bg-indigo-50 text-indigo-700 rounded-full px-3 py-1 hover:bg-indigo-100"
              >
                {ex}
              </button>
            ))}
          </div>
        )}

        <form onSubmit={handleSubmit} className="flex gap-2">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="e.g. wireless earbuds under 1500"
            className="flex-1 border rounded-lg px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-indigo-400"
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="bg-indigo-600 text-white rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-50"
          >
            Send
          </button>
        </form>
      </div>
    </div>
  )
} 