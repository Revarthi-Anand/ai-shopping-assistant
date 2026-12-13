import { useState, useEffect } from 'react'
import ChatBox from './components/ChatBox'
import ProductGrid from './components/ProductGrid'
import ProfilePanel from './components/ProfilePanel'
import { API_URL } from './config'

export default function App() {
  const [user, setUser] = useState(null)
  const [checking, setChecking] = useState(true)

  // Restore the signed-in user after a page refresh
  useEffect(() => {
    const id = localStorage.getItem('user_id')
    if (!id) {
      setChecking(false)
      return
    }
    fetch(`${API_URL}/users/${id}`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data) setUser(data)
        else localStorage.removeItem('user_id')
      })
      .catch(() => {})
      .finally(() => setChecking(false))
  }, [])

  function handleCreated(newUser) {
    localStorage.setItem('user_id', newUser.user_id)
    setUser(newUser)
  }

  function handleSignOut() {
    localStorage.removeItem('user_id')
    setUser(null)
  }

  async function handleToggleLike(productId) {
    if (!user) return
    const res = await fetch(`${API_URL}/users/${user.user_id}/likes`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ product_id: productId }),
    })
    if (res.ok) setUser(await res.json())
  }

  return (
    <div className="min-h-screen bg-gray-100">
      <header className="bg-indigo-600 text-white p-4 shadow">
        <h1 className="text-2xl font-bold">AI Smart Shopping Assistant</h1>
        <p className="text-sm text-indigo-100">
          Multi-agent, personalized shopping powered by LLMs and RAG
        </p>
      </header>

      <main className="max-w-6xl mx-auto p-6 space-y-10">
        <section>
          <h2 className="text-xl font-semibold mb-3">Ask the AI assistant</h2>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2">
              <ChatBox user={user} />
            </div>
            {checking ? (
              <p className="text-gray-500">Loading profile...</p>
            ) : (
              <ProfilePanel user={user} onCreated={handleCreated} onSignOut={handleSignOut} />
            )}
          </div>
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3">Browse all products</h2>
          <ProductGrid user={user} onToggleLike={handleToggleLike} />
        </section>
      </main>
    </div>
  )
}