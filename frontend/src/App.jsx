import React, { useEffect, useMemo, useRef, useState } from 'react'
import {
  ArrowUp,
  BarChart3,
  FileText,
  Menu,
  Paperclip,
  Search,
  Share2,
  X,
} from 'lucide-react'
import Sidebar from './components/Sidebar'
import InsightCard from './components/InsightCard'

function getSessionId() {
  const key = 'dialogix_session_id'
  let sid = sessionStorage.getItem(key)
  if (!sid) {
    sid = 'sess_' + Math.random().toString(36).slice(2, 10)
    sessionStorage.setItem(key, sid)
  }
  return sid
}

export default function App() {
  const sessionId = useMemo(() => getSessionId(), [])

  const [fileMeta, setFileMeta] = useState({
    loaded: false,
    filename: '',
    file_size: '',
    row_count: 0,
    col_count: 0,
    schema: [],
  })
  const [datasetToken, setDatasetToken] = useState(
    () => sessionStorage.getItem('dialogix_dataset_token') || ''
  )
  const [turns, setTurns] = useState([])
  const [question, setQuestion] = useState('')
  const [loadingQuestion, setLoadingQuestion] = useState(null)
  const [sidebarOpen, setSidebarOpen] = useState(false)

  const [searchOpen, setSearchOpen] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [reportItems, setReportItems] = useState([])
  const [reportModalOpen, setReportModalOpen] = useState(false)
  const [toast, setToast] = useState('')

  const feedEndRef = useRef(null)
  const inputRef = useRef(null)
  const attachInputRef = useRef(null)
  const toastTimerRef = useRef(null)

  const showToast = (msg) => {
    setToast(msg)
    clearTimeout(toastTimerRef.current)
    toastTimerRef.current = setTimeout(() => setToast(''), 2600)
  }

  useEffect(() => {
    fetch(`/api/state?session_id=${encodeURIComponent(sessionId)}`)
      .then((r) => r.json())
      .then((state) => {
        if (state.loaded) {
          setFileMeta({
            loaded: true,
            filename: state.filename,
            file_size: state.file_size,
            row_count: state.row_count,
            col_count: state.col_count,
            schema: state.schema || [],
          })
        }
        if (state.chat_history?.length) {
          setTurns(
            state.chat_history.map((t, i) => ({
              id: t.id || `hist_${i}`,
              question: t.question,
              answer_text: t.answer_summary,
              chart_data: t.chart_data,
              kpi_summary: t.kpi_summary,
              export_rows: t.export_rows,
            }))
          )
        }
      })
      .catch(() => {})
  }, [sessionId])

  useEffect(() => {
    feedEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [turns, loadingQuestion])

  const handleLoadDemo = async () => {
    showToast('Loading Demo Data...')
    try {
      const res = await fetch('/api/demo', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sessionId }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Failed to load demo data')
      setFileMeta({
        loaded: true,
        filename: data.filename,
        file_size: data.file_size,
        row_count: data.row_count,
        col_count: data.col_count,
        schema: data.schema || [],
      })
      if (data.dataset_token) {
        setDatasetToken(data.dataset_token)
        sessionStorage.setItem('dialogix_dataset_token', data.dataset_token)
      }
      showToast(`Loaded ${data.filename}`)
      return data.dataset_token || true
    } catch (err) {
      showToast(err.message || 'Error loading demo data')
      return false
    }
  }

  const handleUploadFile = async (file) => {
    if (!file) return
    if (file.size > 4.5 * 1024 * 1024) {
      showToast('File exceeds 4.5 MB Vercel serverless limit. Please upload a smaller file.')
      return
    }
    const formData = new FormData()
    formData.append('file', file)
    showToast(`Uploading ${file.name}...`)
    try {
      const res = await fetch(
        `/api/upload?session_id=${encodeURIComponent(sessionId)}`,
        {
          method: 'POST',
          body: formData,
        }
      )
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Upload failed')
      setFileMeta({
        loaded: true,
        filename: data.filename,
        file_size: data.file_size,
        row_count: data.row_count,
        col_count: data.col_count,
        schema: data.schema || [],
      })
      if (data.dataset_token) {
        setDatasetToken(data.dataset_token)
        sessionStorage.setItem('dialogix_dataset_token', data.dataset_token)
      }
      showToast(`Loaded ${data.filename}`)
    } catch (err) {
      showToast(err.message || 'Could not upload file')
    }
  }

  const handleAsk = async (rawQ) => {
    const q = rawQ.trim()
    if (!q || loadingQuestion) return

    let activeToken = datasetToken
    if (!fileMeta.loaded) {
      const resToken = await handleLoadDemo()
      if (!resToken) return
      if (typeof resToken === 'string') activeToken = resToken
    }

    setQuestion('')
    setLoadingQuestion(q)

    const recentHistory = turns.slice(-3).map((t) => ({
      question: t.question,
      answer_summary: t.answer_text || '',
    }))

    try {
      const res = await fetch('/api/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question: q,
          session_id: sessionId,
          dataset_token: activeToken || undefined,
          history: recentHistory,
        }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Query failed')
      setTurns((prev) => [
        ...prev,
        {
          id: `t_${Date.now()}`,
          question: data.question || q,
          answer_text: data.answer_text,
          chart_data: data.chart_data,
          kpi_summary: data.kpi_summary,
          export_rows: data.export_rows,
        },
      ])
    } catch (err) {
      showToast(err.message || 'Error analyzing data')
    } finally {
      setLoadingQuestion(null)
      inputRef.current?.focus()
    }
  }

  const handleClearChat = async () => {
    await fetch('/api/clear', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sessionId }),
    })
    setTurns([])
    showToast('Conversation cleared')
  }

  const handleExportCsv = (rows, filenameBase) => {
    if (!rows || !rows.length) {
      showToast('No tabular rows available to export.')
      return
    }
    const headers = Object.keys(rows[0])
    const csvLines = [
      headers.map((h) => `"${String(h).replace(/"/g, '""')}"`).join(','),
      ...rows.map((r) =>
        headers.map((h) => `"${String(r[h] ?? '').replace(/"/g, '""')}"`).join(',')
      ),
    ]
    const blob = new Blob([csvLines.join('\n')], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${filenameBase}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  const handleShare = async () => {
    if (!turns.length) {
      showToast('Ask a question first to share insights.')
      return
    }
    const text = turns
      .map((t) => `Q: ${t.question}\nA: ${t.answer_text}`)
      .join('\n\n---\n\n')
    try {
      await navigator.clipboard.writeText(text)
      showToast('Conversation copied to clipboard')
    } catch {
      showToast('Clipboard permission unavailable')
    }
  }

  const filteredTurns = searchQuery.trim()
    ? turns.filter((t) =>
        `${t.question} ${t.answer_text}`
          .toLowerCase()
          .includes(searchQuery.trim().toLowerCase())
      )
    : turns

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-white text-[#18181B]">
      {/* Left Sidebar (Dark #18181B) */}
      <Sidebar
        fileMeta={fileMeta}
        onUploadFile={handleUploadFile}
        onLoadDemo={handleLoadDemo}
        onInsertColumn={(col) => {
          setQuestion((prev) => (prev.trim() ? `${prev.trim()} ${col}` : col))
          inputRef.current?.focus()
        }}
        onClearChat={handleClearChat}
        isOpen={sidebarOpen}
        onCloseMobile={() => setSidebarOpen(false)}
      />

      {/* Main Canvas Area (Light #FFFFFF) */}
      <main className="relative flex min-w-0 flex-1 flex-col bg-white">
        {/* Top Navigation Bar */}
        <header className="flex h-[60px] min-h-[60px] items-center justify-between border-b border-[#E4E4E7] bg-white px-4 sm:px-7">
          <div className="flex items-center gap-2.5 text-[15px]">
            <button
              type="button"
              onClick={() => setSidebarOpen((v) => !v)}
              className="rounded-lg border border-[#E4E4E7] p-1.5 text-[#18181B] md:hidden"
              aria-label="Toggle sidebar"
            >
              <Menu className="h-4 w-4" />
            </button>
            <span className="font-bold text-[#18181B]">AI Canvas</span>
            <span className="font-normal text-[#A1A1AA]">/</span>
            <span className="font-medium text-[#3F3F46]">Dialogix v1.0</span>
          </div>

          <div className="flex items-center gap-1.5">
            {reportItems.length > 0 && (
              <button
                type="button"
                onClick={() => setReportModalOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[13px] font-medium text-[#52525B] transition hover:bg-[#F4F4F5] hover:text-[#18181B]"
              >
                <FileText className="h-4 w-4" />
                <span>Report</span>
                <span className="rounded-full bg-[#F97316] px-1.5 py-0.5 text-[10px] font-bold leading-none text-white">
                  {reportItems.length}
                </span>
              </button>
            )}
            <button
              type="button"
              onClick={handleShare}
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[13px] font-medium text-[#52525B] transition hover:bg-[#F4F4F5] hover:text-[#18181B]"
            >
              <Share2 className="h-4 w-4" />
              <span>Share</span>
            </button>
            <button
              type="button"
              onClick={() => setSearchOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[13px] font-medium text-[#52525B] transition hover:bg-[#F4F4F5] hover:text-[#18181B]"
            >
              <Search className="h-4 w-4" />
              <span>Search</span>
            </button>
          </div>
        </header>

        {/* Collapsible Search Drawer */}
        {searchOpen && (
          <div className="border-b border-[#E4E4E7] bg-[#FAFAFA] px-4 py-2.5 sm:px-7">
            <div className="mx-auto flex max-w-[920px] items-center gap-2.5 rounded-[10px] border border-[#E4E4E7] bg-white px-3 py-1.5">
              <Search className="h-4 w-4 text-[#71717A]" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Filter insights in this conversation..."
                autoFocus
                className="flex-1 border-none bg-transparent text-[13px] text-[#18181B] outline-none placeholder:text-[#A1A1AA]"
              />
              <button
                type="button"
                onClick={() => {
                  setSearchOpen(false)
                  setSearchQuery('')
                }}
                className="text-[#71717A] hover:text-[#18181B]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}

        {/* Chat & Insight Feed */}
        <section className="flex-1 overflow-y-auto px-4 pb-5 pt-7 sm:px-7">
          <div className="mx-auto flex max-w-[920px] flex-col gap-6">
            {turns.length === 0 && !loadingQuestion ? (
              <div className="mx-auto mt-12 flex max-w-[600px] flex-col items-center gap-3 text-center">
                <div className="flex h-12 w-12 items-center justify-center rounded-[14px] border border-[#FFEDD5] bg-[#FFF7ED] text-[#F97316]">
                  <BarChart3 className="h-6 w-6" />
                </div>
                <h2 className="text-xl font-bold tracking-[-0.02em] text-[#18181B]">
                  Ask anything about your business data
                </h2>
                <p className="text-sm leading-relaxed text-[#71717A]">
                  Upload an Excel, CSV, PDF, or Word table from the sidebar—or start
                  immediately with our sample dataset.
                </p>
                <div className="mt-2 flex flex-wrap justify-center gap-2">
                  {!fileMeta.loaded && (
                    <button
                      type="button"
                      onClick={handleLoadDemo}
                      className="rounded-full bg-[#F97316] px-4 py-2 text-[13px] font-semibold text-white transition hover:bg-[#EA580C]"
                    >
                      Load Demo Data
                    </button>
                  )}
                  {[
                    'What are the top 5 products by total revenue?',
                    'Show me total revenue by region',
                    'Show me total revenue by date',
                  ].map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => handleAsk(prompt)}
                      className="rounded-full border border-[#E4E4E7] bg-white px-3.5 py-2 text-[13px] font-medium text-[#18181B] transition hover:border-[#F97316] hover:bg-[#FFF7ED]"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              filteredTurns.map((turn) => (
                <InsightCard
                  key={turn.id}
                  turn={turn}
                  turnId={turn.id}
                  onExportCsv={handleExportCsv}
                  onAddToReport={(item) => {
                    setReportItems((prev) => [...prev, item])
                    showToast('Insight added to Report')
                  }}
                  onFollowUp={() => {
                    setQuestion('Follow up: ')
                    inputRef.current?.focus()
                  }}
                  onToast={showToast}
                />
              ))
            )}

            {loadingQuestion && (
              <div className="flex flex-col gap-4">
                <div className="flex justify-end">
                  <div className="max-w-[68%] rounded-[14px] bg-[#F4F4F5] px-[18px] py-[13px] text-[14px] font-medium text-[#18181B]">
                    {loadingQuestion}
                  </div>
                </div>
                <div className="flex items-center gap-3 rounded-[14px] border border-[#E4E4E7] bg-white px-5 py-4 text-[13.5px] text-[#71717A]">
                  <div className="h-4 w-4 animate-spin rounded-full border-2 border-[#E4E4E7] border-t-[#F97316]" />
                  <span>
                    Analyzing {fileMeta.filename || 'your dataset'}...
                  </span>
                </div>
              </div>
            )}

            <div ref={feedEndRef} />
          </div>
        </section>

        {/* Bottom Input Bar (Sticky) */}
        <div className="bg-gradient-to-b from-transparent via-white/90 to-white px-4 pb-5 pt-3 sm:px-7">
          <form
            onSubmit={(e) => {
              e.preventDefault()
              handleAsk(question)
            }}
            className="mx-auto flex max-w-[920px] items-center gap-2.5 rounded-full border border-[#E4E4E7] bg-white py-[7px] pl-3.5 pr-2 shadow-[0_4px_20px_rgba(0,0,0,0.05)] transition focus-within:border-[#D4D4D8] focus-within:shadow-[0_6px_24px_rgba(0,0,0,0.08)]"
          >
            <button
              type="button"
              onClick={() => attachInputRef.current?.click()}
              title="Attach data file"
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-[#71717A] transition hover:bg-[#F4F4F5] hover:text-[#18181B]"
            >
              <Paperclip className="h-[18px] w-[18px]" />
            </button>
            <input
              ref={attachInputRef}
              type="file"
              accept=".csv,.xlsx,.xls,.pdf,.docx"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0]
                if (file) {
                  handleUploadFile(file)
                  e.target.value = ''
                }
              }}
            />

            <input
              ref={inputRef}
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask your data anything..."
              className="min-w-0 flex-1 border-none bg-transparent text-[14px] text-[#18181B] outline-none placeholder:text-[#A1A1AA]"
            />

            <div className="hidden shrink-0 items-center gap-1.5 md:flex">
              <button
                type="button"
                onClick={() => handleAsk('Compare sales across categories')}
                className="rounded-md px-2 py-1 text-xs font-medium text-[#71717A] transition hover:bg-[#F4F4F5] hover:text-[#18181B]"
              >
                Compare sales
              </button>
              <span className="text-[11px] text-[#D4D4D8]">•</span>
              <button
                type="button"
                onClick={() => handleAsk('Show me total revenue by region')}
                className="rounded-md px-2 py-1 text-xs font-medium text-[#71717A] transition hover:bg-[#F4F4F5] hover:text-[#18181B]"
              >
                Regional breakdown
              </button>
            </div>

            <button
              type="submit"
              disabled={Boolean(loadingQuestion)}
              aria-label="Send question"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#F97316] text-white transition hover:bg-[#EA580C] active:scale-95 disabled:bg-[#FB923C]"
            >
              <ArrowUp className="h-4 w-4" strokeWidth={2.5} />
            </button>
          </form>
        </div>
      </main>

      {/* Report Modal */}
      {reportModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-5"
          onClick={() => setReportModalOpen(false)}
        >
          <div
            className="flex max-h-[80vh] w-full max-w-[560px] flex-col overflow-hidden rounded-[14px] border border-[#E4E4E7] bg-white shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-[#E4E4E7] px-5 py-4">
              <h3 className="text-[15px] font-bold">Saved Report Insights</h3>
              <button
                type="button"
                onClick={() => setReportModalOpen(false)}
                className="text-[#71717A] hover:text-[#18181B]"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex flex-col gap-3 overflow-y-auto p-5">
              {reportItems.length === 0 ? (
                <p className="text-[13.5px] text-[#71717A]">
                  No insights added yet. Click &quot;Add to Report&quot; under any AI response.
                </p>
              ) : (
                reportItems.map((item, idx) => (
                  <div
                    key={idx}
                    className="flex flex-col gap-1.5 rounded-[10px] border border-[#E4E4E7] p-3.5"
                  >
                    <div className="text-[13px] font-semibold text-[#18181B]">
                      {item.question}
                    </div>
                    <div className="text-[12.5px] leading-relaxed text-[#3F3F46]">
                      {item.answer}
                    </div>
                  </div>
                ))
              )}
            </div>
            <div className="flex justify-end border-t border-[#E4E4E7] px-5 py-3">
              <button
                type="button"
                onClick={async () => {
                  if (!reportItems.length) return
                  const md = reportItems
                    .map((i) => `### ${i.question}\n${i.answer}`)
                    .join('\n\n')
                  await navigator.clipboard.writeText(md)
                  showToast('Report copied as Markdown')
                }}
                className="rounded-lg border border-[#E4E4E7] px-3 py-1.5 text-[13px] font-medium text-[#18181B] hover:bg-[#F4F4F5]"
              >
                Copy Markdown Report
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Toast */}
      {toast && (
        <div className="fixed bottom-24 left-1/2 z-50 -translate-x-1/2 rounded-full bg-[#18181B] px-4 py-2 text-[13px] font-medium text-[#FAFAFA] shadow-lg">
          {toast}
        </div>
      )}
    </div>
  )
}
