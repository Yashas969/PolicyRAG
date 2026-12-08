import React, { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeSanitize from 'rehype-sanitize'
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  Loader2,
  Send,
  Shield,
  Trash2,
} from 'lucide-react'

const FALLBACK_EXAMPLES = [
  "What is the company's remote work policy?",
  'How many paid annual leave days are employees entitled to?',
  "What are the company's travel reimbursement limits?",
  'What are the password security requirements?',
  'What should an employee do in case of a security incident?',
  'What are the rules for accessing production systems?',
  "What is the company's data protection policy?",
  'What are the employee code of conduct requirements?',
  "What is the company's working hours policy?",
  'What are the latest changes in the company\'s policies?',
]

const ROLES = [
  { value: 'public', label: 'Public' },
  { value: 'employee', label: 'Employee' },
  { value: 'manager', label: 'Manager' },
  { value: 'engineering', label: 'Engineering' },
  { value: 'security', label: 'Security' },
  { value: 'admin', label: 'Admin' },
]

function normalizeMarkdown(text) {
  if (!text || typeof text !== 'string') return ''
  return text.replace(/\r\n/g, '\n').trim()
}

export default function App() {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [userRole, setUserRole] = useState('employee')
  const [examples, setExamples] = useState(FALLBACK_EXAMPLES)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [health, setHealth] = useState({ status: 'checking', indexVectors: 0, llmConfigured: false })
  const [llmVerify, setLlmVerify] = useState({ status: 'idle', text: '' })
  const messagesEndRef = useRef(null)

  useEffect(() => {
    let active = true

    fetch('/api/health')
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error('Backend unreachable'))))
      .then((data) => {
        if (!active) return
        setHealth({
          status: data.status === 'ok' ? 'online' : 'offline',
          indexVectors: data.index_vectors ?? 0,
          llmConfigured: Boolean(data.llm_configured),
        })
      })
      .catch(() => {
        if (!active) return
        setHealth({ status: 'offline', indexVectors: 0, llmConfigured: false })
      })

    fetch('/api/examples')
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!active || !data?.examples) return
        const unique = Array.from(new Set(data.examples)).slice(0, 10)
        if (unique.length === 10) {
          setExamples(unique)
        }
      })
      .catch(() => {
        // Keep FALLBACK_EXAMPLES
      })

    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  async function submitQuestion(rawQuestion) {
    const question = rawQuestion.trim()
    if (!question || loading) return

    setError('')
    setInput('')
    setMessages((prev) => [
      ...prev,
      { id: Date.now(), role: 'user', content: question, userRole },
    ])
    setLoading(true)

    try {
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, user_role: userRole, top_k: 3 }),
      })

      const data = await response.json().catch(() => ({}))
      if (!response.ok) {
        throw new Error(data.detail || `Request failed with status ${response.status}`)
      }

      setMessages((prev) => [
        ...prev,
        {
          id: Date.now() + 1,
          role: 'assistant',
          content: normalizeMarkdown(data.answer),
          sources: Array.isArray(data.sources) ? data.sources : [],
          generationMethod: data.generation_method || 'unknown',
          providerInfo: data.provider_info || {},
        },
      ])
    } catch (err) {
      setError(err.message || 'Unable to reach PolicyRAG backend.')
    } finally {
      setLoading(false)
    }
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      submitQuestion(input)
    }
  }

  function handleClearChat() {
    setMessages([])
    setError('')
  }

  async function handleVerifyLlm() {
    setLlmVerify({ status: 'checking', text: 'Checking...' })
    try {
      const res = await fetch('/api/llm-verify', { method: 'POST' })
      const data = await res.json().catch(() => ({}))
      if (res.ok && data.verified) {
        const provider = data.provider || 'LLM'
        const model = data.model ? `: ${data.model}` : ''
        const latency = data.latency_ms ? ` (${data.latency_ms}ms)` : ''
        setLlmVerify({ status: 'verified', text: `LLM Verified (${provider}${model})${latency}` })
      } else {
        setLlmVerify({
          status: 'failed',
          text: data.message || 'LLM verification failed',
        })
      }
    } catch {
      setLlmVerify({ status: 'failed', text: 'Unable to reach backend' })
    }
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="brand">
          <div className="brand-icon">
            <Shield size={20} />
          </div>
          <div>
            <h1 className="brand-title">PolicyRAG</h1>
            <p className="brand-subtitle">Enterprise Policy Intelligence & Compliance Assistant</p>
          </div>
        </div>

        <div className="header-controls">
          <div className="status-pill" title="Backend & Vector Index Status">
            <span className={`status-dot ${health.status}`} />
            <span>
              {health.status === 'online'
                ? `Online (${health.indexVectors} chunks)`
                : health.status === 'checking'
                  ? 'Connecting...'
                  : 'Backend Offline'}
            </span>
          </div>

          <button
            type="button"
            className="verify-btn"
            onClick={handleVerifyLlm}
            disabled={llmVerify.status === 'checking'}
            title="Test live LLM connectivity"
          >
            {llmVerify.status === 'checking' ? (
              <Loader2 size={14} className="spin" />
            ) : (
              <CheckCircle2 size={14} />
            )}
            <span>{llmVerify.status === 'checking' ? 'Verifying...' : 'Verify LLM'}</span>
          </button>

          {llmVerify.status === 'verified' && (
            <div className="verify-pill verified" title={llmVerify.text}>
              <CheckCircle2 size={13} />
              <span>{llmVerify.text}</span>
            </div>
          )}
          {llmVerify.status === 'failed' && (
            <div className="verify-pill failed" title={llmVerify.text}>
              <AlertCircle size={13} />
              <span>{llmVerify.text}</span>
            </div>
          )}

          <label className="role-control">
            <span>Role:</span>
            <select
              className="role-select"
              value={userRole}
              onChange={(e) => setUserRole(e.target.value)}
              aria-label="Select RBAC Role"
            >
              {ROLES.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                </option>
              ))}
            </select>
          </label>

          <button
            type="button"
            className="clear-btn"
            onClick={handleClearChat}
            disabled={messages.length === 0 && !error}
          >
            <Trash2 size={14} />
            <span>Clear Chat</span>
          </button>
        </div>
      </header>

      <div className="workspace">
        <aside className="sidebar">
          <h2 className="sidebar-heading">Suggested Questions</h2>
          <div className="examples-list">
            {examples.map((q) => (
              <button
                key={q}
                type="button"
                className="example-btn"
                onClick={() => submitQuestion(q)}
                disabled={loading}
              >
                {q}
              </button>
            ))}
          </div>
          <div className="sidebar-footer">
            Access control is enforced before policy excerpts reach the LLM. Answers are grounded in active company policies unless historical versions are requested.
          </div>
        </aside>

        <main className="chat-pane">
          <div className="messages-scroll">
            {messages.length === 0 && !loading && (
              <div className="empty-state">
                <h2>Ask a Company Policy Question</h2>
                <p>
                  Select your role above, click one of the 10 suggested questions on the left, or type your own compliance question below.
                </p>
              </div>
            )}

            {messages.map((msg) => (
              <div key={msg.id} className={`message-row ${msg.role}`}>
                <div className="message-meta">
                  {msg.role === 'user' ? `You (${msg.userRole})` : 'PolicyRAG Assistant'}
                </div>

                {msg.role === 'user' ? (
                  <div className="bubble user">{msg.content}</div>
                ) : (
                  <div className="bubble assistant">
                    <div className="markdown-body">
                      <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        rehypePlugins={[rehypeSanitize]}
                      >
                        {msg.content || "I don't have sufficient evidence in the company policies to answer that question."}
                      </ReactMarkdown>
                    </div>

                    {msg.sources && msg.sources.length > 0 && (
                      <div className="sources-section">
                        <div className="sources-title">
                          <FileText size={14} />
                          <span>Policy Citations ({msg.sources.length})</span>
                        </div>
                        <div className="sources-grid">
                          {msg.sources.map((src, idx) => (
                            <div key={`${src.policy_id}-${src.version}-${idx}`} className="source-card">
                              <div className="source-header">
                                [{src.policy_id} v{src.version}] {src.title}
                              </div>
                              <div className="source-meta">
                                {src.department} • {src.status} • Access: {src.access_level} • Score: {src.similarity_score}
                              </div>
                              <p className="source-preview">{src.text_preview}</p>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}

            {loading && (
              <div className="message-row assistant">
                <div className="loading-bubble">
                  <Loader2 size={16} className="spin" />
                  <span>Searching authorized policies and generating answer...</span>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {error && (
            <div className="error-banner" role="alert">
              <AlertCircle size={16} />
              <span>{error}</span>
            </div>
          )}

          <div className="composer-wrap">
            <div className="composer">
              <textarea
                className="composer-input"
                rows={1}
                placeholder="Ask a question about company policies... (Press Enter to send)"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                disabled={loading}
              />
              <button
                type="button"
                className="send-btn"
                onClick={() => submitQuestion(input)}
                disabled={loading || !input.trim()}
              >
                <Send size={15} />
                <span>Send</span>
              </button>
            </div>
          </div>
        </main>
      </div>
    </div>
  )
}
