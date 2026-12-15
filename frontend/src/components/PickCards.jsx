function Badge({ ok = true, children }) {
  return (
    <span
      className={`text-xs font-medium rounded-full px-2 py-0.5 ${
        ok ? 'bg-emerald-100 text-emerald-800' : 'bg-red-100 text-red-700'
      }`}
    >
      {children}
    </span>
  )
}

function VerificationBar({ v }) {
  if (!v) return null
  return (
    <div className="flex flex-wrap gap-2">
      {v.budget_ok === true && <Badge>Verified: within your budget</Badge>}
      {v.budget_ok === false && <Badge ok={false}>Over budget</Badge>}
      <Badge ok={v.grounded}>
        {v.grounded ? `Verified: from ${v.source}` : 'Source not verified'}
      </Badge>
      <Badge>
        {v.corrected > 0 ? `${v.corrected} price claim corrected` : 'Prices in reasons checked'}
      </Badge>
    </div>
  )
}

function Breakdown({ b }) {
  if (!b) return null
  return (
    <details className="mt-2 text-xs text-gray-500">
      <summary className="cursor-pointer font-medium text-indigo-700">How was this ranked?</summary>
      <ul className="mt-1 space-y-0.5">
        <li>
          Store rating: {b.rating ?? 'n/a'} from {Number(b.votes || 0).toLocaleString('en-IN')} ratings
        </li>
        <li>Trust-adjusted rating: {b.adjusted_rating}</li>
        <li>Price factor: -{b.price_penalty}</li>
        <li className="font-medium text-gray-700">Final score: {b.score}</li>
      </ul>
    </details>
  )
}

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
        {product.rating ? (
          <span className="text-yellow-600">
            Rating: {product.rating}
            {product.rating_count ? ` (${Number(product.rating_count).toLocaleString('en-IN')})` : ''}
          </span>
        ) : null}
      </div>
      {product.delivery && <p className="text-xs text-gray-500 mt-1">{product.delivery}</p>}
      {product.warning && (
        <p className="mt-2 text-xs text-amber-800 bg-amber-50 rounded px-2 py-1">{product.warning}</p>
      )}
      {product.reason && (
        <p className="mt-2 text-sm text-gray-600">
          <span className="font-semibold text-gray-800">Why: </span>
          {product.reason}
        </p>
      )}
      {product.basis && (
        <p className="mt-2 text-xs font-medium text-indigo-700">{product.basis}</p>
      )}
      <Breakdown b={product.breakdown} />
      {product.url && (
        <a
          href={product.url}
          target="_blank"
          rel="noreferrer"
          className="inline-block mt-3 text-sm font-medium text-indigo-600 hover:underline"
        >
          View offers
        </a>
      )}
    </div>
  )
}

export default function PickCards({ picks, verification }) {
  const all = [picks.top, ...picks.alternatives]
  const isLive = all.some((p) => p.url)

  return (
    <div className="mt-3 space-y-3">
      <VerificationBar v={verification} />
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
      {isLive && (
        <p className="text-xs text-gray-400">
          Prices come from Google Shopping and may change. Check the store before buying.
        </p>
      )}
    </div>
  )
}