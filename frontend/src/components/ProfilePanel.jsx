import { useState } from 'react'
import { API_URL } from '../config'

const CATEGORIES = ['Electronics', 'Footwear', 'Accessories', 'Clothing', 'Home']

export default function ProfilePanel({ user, onCreated, onSignOut }) {
  const [name, setName] = useState('')
  const [interests, setInterests] = useState([])
  const [budget, setBudget] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  function toggleInterest(c) {
    setInterests((prev) => (prev.includes(c) ? prev.filter((x) => x !== c) : [...prev, c]))
  }

  async function handleSubmit(e) {
    e.preventDefault()
    if (!name.trim()) {
      setError('Please enter your name.')
      return
    }
    setSaving(true)
    setError('')
    try {
      const res = await fetch(`${API_URL}/users`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, interests, budget: budget ? Number(budget) : null }),
      })
      if (!res.ok) throw new Error()
      onCreated(await res.json())
    } catch {
      setError('Could not create the profile. Is the backend running?')
    } finally {
      setSaving(false)
    }
  }

  if (user) {
    return (
      <div className="bg-white rounded-xl shadow p-5 h-[520px] flex flex-col">
        <p className="text-xs font-semibold text-indigo-600 uppercase">Your profile</p>
        <h3 className="text-xl font-semibold mt-1">Hi, {user.name}</h3>

        <dl className="mt-4 space-y-3 text-sm">
          <div>
            <dt className="text-gray-500">Interests</dt>
            <dd className="font-medium">
              {user.interests.length ? user.interests.join(', ') : 'None selected'}
            </dd>
          </div>
          <div>
            <dt className="text-gray-500">Usual budget</dt>
            <dd className="font-medium">{user.budget ? `Rs ${user.budget}` : 'Not set'}</dd>
          </div>
          <div>
            <dt className="text-gray-500">Liked products</dt>
            <dd className="font-medium">{user.liked.length}</dd>
          </div>
        </dl>

        <p className="mt-4 text-xs text-gray-500">
          Like products in the catalog below. The assistant uses your interests and likes to
          personalize its suggestions.
        </p>

        <button
          onClick={onSignOut}
          className="mt-auto border border-gray-300 rounded-lg px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
        >
          Sign out
        </button>
      </div>
    )
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="bg-white rounded-xl shadow p-5 h-[520px] overflow-y-auto flex flex-col"
    >
      <p className="text-xs font-semibold text-indigo-600 uppercase">Personalize</p>
      <h3 className="text-xl font-semibold mt-1">Create your profile</h3>

      <label className="mt-4 text-sm text-gray-600">Name</label>
      <input
        value={name}
        onChange={(e) => setName(e.target.value)}
        className="border rounded-lg px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-indigo-400"
        placeholder="Your name"
      />

      <label className="mt-4 text-sm text-gray-600">Interests</label>
      <div className="flex flex-wrap gap-2 mt-1">
        {CATEGORIES.map((c) => (
          <button
            type="button"
            key={c}
            onClick={() => toggleInterest(c)}
            className={`text-xs rounded-full px-3 py-1 border ${
              interests.includes(c)
                ? 'bg-indigo-600 text-white border-indigo-600'
                : 'bg-white text-indigo-700 border-indigo-300'
            }`}
          >
            {c}
          </button>
        ))}
      </div>

      <label className="mt-4 text-sm text-gray-600">Usual budget (Rs)</label>
      <input
        type="number"
        min="0"
        value={budget}
        onChange={(e) => setBudget(e.target.value)}
        className="border rounded-lg px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-indigo-400"
        placeholder="e.g. 3000"
      />

      {error && <p className="mt-3 text-sm text-red-600">{error}</p>}

      <button
        type="submit"
        disabled={saving}
        className="mt-auto bg-indigo-600 text-white rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-50"
      >
        {saving ? 'Saving...' : 'Save profile'}
      </button>
    </form>
  )
}