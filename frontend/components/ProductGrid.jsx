import { useState, useEffect } from 'react'
import { API_URL } from '../config'

export default function ProductGrid() {
  const [products, setProducts] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    fetch(`${API_URL}/products`)
      .then((res) => res.json())
      .then((data) => {
        setProducts(data)
        setLoading(false)
      })
      .catch(() => {
        setError('Could not load products. Is the backend running?')
        setLoading(false)
      })
  }, [])

    if (loading)
    return (
      <p className="text-gray-500">
        Loading products... (the free server can take up to a minute to wake up)
      </p>
    )
  if (error) return <p className="text-red-600">{error}</p>

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
      {products.map((p) => (
        <div key={p.id} className="bg-white rounded-xl shadow p-5">
          <span className="text-xs font-semibold text-indigo-600 uppercase">{p.category}</span>
          <h3 className="text-lg font-semibold mt-1">{p.name}</h3>
          <p className="text-sm text-gray-600 mt-2">{p.description}</p>
          <div className="flex justify-between items-center mt-4">
            <span className="text-xl font-bold">₹{p.price}</span>
            <span className="text-sm text-yellow-600">⭐ {p.rating}</span>
          </div>
        </div>
      ))}
    </div>
  )
}