function ProductCard({ product, highlight }) {
  return (
    <div
      className={`rounded-xl bg-white p-4 border ${
        highlight ? 'border-indigo-500 ring-2 ring-indigo-100' : 'border-gray-200'
      }`}
    >
      {highlight && (
        <span className="inline-block text-xs font-semibold text-white bg-indigo-600 rounded-full px-2 py-0.5 mb-2">
          Top pick
        </span>
      )}
      {product.image && (
        <img src={product.image} alt={product.name} className="h-24 object-contain mb-2" />
      )}
      <p className="text-xs font-semibold text-indigo-600 uppercase">
        {product.store || product.category}
      </p>
      <h4 className="font-semibold text-gray-900">{product.name}</h4>
      <div className="flex justify-between items-center mt-1 text-sm">
        <span className="font-bold">Rs {product.price}</span>
        {product.rating ? <span className="text-yellow-600">Rating: {product.rating}</span> : null}
      </div>
      {product.reason && (
        <p className="mt-2 text-sm text-gray-600">
          <span className="font-semibold text-gray-800">Why: </span>
          {product.reason}
        </p>
      )}
      {product.url && (
        <a
          href={product.url}
          target="_blank"
          rel="noreferrer"
          className="inline-block mt-3 text-sm font-medium text-indigo-600 hover:underline"
        >
          View on {product.store || 'store'}
        </a>
      )}
    </div>
  )
}

export default function PickCards({ picks }) {
  return (
    <div className="mt-3 space-y-3">
      <ProductCard product={picks.top} highlight />
      {picks.alternatives.length > 0 && (
        <>
          <p className="text-xs font-semibold text-gray-500 uppercase">Also consider</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {picks.alternatives.map((p) => (
              <ProductCard key={p.id} product={p} />
            ))}
          </div>
        </>
      )}
    </div>
  )
}