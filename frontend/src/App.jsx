import ChatBox from './components/ChatBox'
import ProductGrid from './components/ProductGrid'

export default function App() {
  return (
    <div className="min-h-screen bg-gray-100">
      <header className="bg-indigo-600 text-white p-4 shadow">
        <h1 className="text-2xl font-bold">AI Smart Shopping Assistant</h1>
        <p className="text-sm text-indigo-100">Multi-agent, personalized shopping powered by LLMs and RAG</p>
      </header>

      <main className="max-w-6xl mx-auto p-6 space-y-10">
        <section>
          <h2 className="text-xl font-semibold mb-3">Ask the AI assistant</h2>
          <ChatBox />
        </section>

        <section>
          <h2 className="text-xl font-semibold mb-3">Browse all products</h2>
          <ProductGrid />
        </section>
      </main>
    </div>
  )
}