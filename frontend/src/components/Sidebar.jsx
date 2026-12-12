import React, { useRef } from 'react'
import { FileSpreadsheet, Trash2 } from 'lucide-react'

function formatRowCount(n) {
  if (!n) return '0'
  if (n >= 1000) return `${(n / 1000).toFixed(1).replace(/\.0$/, '')}K`
  return String(n)
}

export default function Sidebar({
  fileMeta,
  onUploadFile,
  onLoadDemo,
  onInsertColumn,
  onClearChat,
  isOpen,
  onCloseMobile,
}) {
  const excelInputRef = useRef(null)
  const pdfInputRef = useRef(null)
  const wordInputRef = useRef(null)

  const handleFileChange = (e) => {
    const file = e.target.files?.[0]
    if (file) {
      onUploadFile(file)
      e.target.value = ''
    }
  }

  return (
    <>
      {isOpen && (
        <div
          className="fixed inset-0 z-20 bg-black/40 md:hidden"
          onClick={onCloseMobile}
        />
      )}
      <aside
        className={`fixed inset-y-0 left-0 z-30 flex w-[300px] min-w-[300px] flex-col justify-between border-r border-[#27272A] bg-[#18181B] px-4 pb-3.5 pt-5 text-[#FAFAFA] transition-transform duration-200 md:static md:translate-x-0 ${
          isOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex flex-col gap-[22px] overflow-y-auto pr-0.5">
          {/* Header */}
          <header className="flex items-start gap-3">
            <div className="flex h-[38px] w-[38px] shrink-0 items-center justify-center rounded-[10px] bg-[#F97316] shadow-[0_2px_10px_rgba(249,115,22,0.35)]">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                <path
                  d="M12 3C7.03 3 3 7.03 3 12C3 16.97 7.03 21 12 21C16.97 21 21 16.97 21 12"
                  stroke="#FFFFFF"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                />
                <path
                  d="M12 7.5C9.51 7.5 7.5 9.51 7.5 12C7.5 14.49 9.51 16.5 12 16.5C14.49 16.5 16.5 14.49 16.5 12"
                  stroke="#FFFFFF"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                />
                <circle cx="12" cy="12" r="2" fill="#FFFFFF" />
              </svg>
            </div>
            <div className="flex min-w-0 flex-col gap-1">
              <h1 className="text-[14.5px] font-bold leading-tight tracking-[-0.01em] text-[#FAFAFA]">
                Ask Your Business Data Anything
              </h1>
              <div className="flex items-center gap-1.5 text-xs text-[#A1A1AA]">
                <span
                  className={`h-[7px] w-[7px] shrink-0 rounded-full ${
                    fileMeta.loaded ? 'bg-[#10B981]' : 'bg-[#52525B]'
                  }`}
                />
                <span className="truncate">
                  {fileMeta.loaded ? fileMeta.filename : 'No file loaded'}
                </span>
              </div>
            </div>
          </header>

          {/* SOURCE Section */}
          <section className="flex flex-col gap-2.5">
            <h2 className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[#71717A]">
              SOURCE
            </h2>
            <div className="grid grid-cols-4 gap-2">
              <button
                type="button"
                onClick={() => excelInputRef.current?.click()}
                className="flex flex-col items-center justify-center gap-1.5 rounded-[10px] border border-[#323236] bg-[#27272A] px-1 py-2.5 text-[#FAFAFA] transition hover:-translate-y-0.5 hover:border-[#F97316] hover:bg-[#2E2E33]"
                title="Upload Excel or CSV"
              >
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                  <rect x="3" y="3" width="18" height="18" rx="3" fill="#16A34A" />
                  <path
                    d="M8 8L16 16M16 8L8 16"
                    stroke="#FFFFFF"
                    strokeWidth="2"
                    strokeLinecap="round"
                  />
                </svg>
                <span className="text-[10.5px] font-medium leading-tight text-[#E4E4E7]">
                  Excel/CSV
                </span>
              </button>

              <button
                type="button"
                onClick={() => pdfInputRef.current?.click()}
                className="flex flex-col items-center justify-center gap-1.5 rounded-[10px] border border-[#323236] bg-[#27272A] px-1 py-2.5 text-[#FAFAFA] transition hover:-translate-y-0.5 hover:border-[#F97316] hover:bg-[#2E2E33]"
                title="Upload PDF with tables"
              >
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                  <rect x="3" y="3" width="18" height="18" rx="3" fill="#DC2626" />
                  <path
                    d="M8 15.5C9.5 12 11.5 9 12 7.5C12.5 9 14.5 12 16 15.5M9 13.5H15"
                    stroke="#FFFFFF"
                    strokeWidth="1.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
                <span className="text-[10.5px] font-medium leading-tight text-[#E4E4E7]">
                  PDF
                </span>
              </button>

              <button
                type="button"
                onClick={() => wordInputRef.current?.click()}
                className="flex flex-col items-center justify-center gap-1.5 rounded-[10px] border border-[#323236] bg-[#27272A] px-1 py-2.5 text-[#FAFAFA] transition hover:-translate-y-0.5 hover:border-[#F97316] hover:bg-[#2E2E33]"
                title="Upload Word (.docx) with table"
              >
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                  <rect x="3" y="3" width="18" height="18" rx="3" fill="#2563EB" />
                  <path
                    d="M7.5 8.5L9.5 15.5L12 10.5L14.5 15.5L16.5 8.5"
                    stroke="#FFFFFF"
                    strokeWidth="1.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
                <span className="text-[10.5px] font-medium leading-tight text-[#E4E4E7]">
                  Word
                </span>
              </button>

              <button
                type="button"
                onClick={onLoadDemo}
                className="flex flex-col items-center justify-center gap-1.5 rounded-[10px] border border-[#323236] bg-[#27272A] px-1 py-2.5 text-[#FAFAFA] transition hover:-translate-y-0.5 hover:border-[#F97316] hover:bg-[#2E2E33]"
                title="Load sample sales dataset"
              >
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                  <ellipse cx="12" cy="6.5" rx="7" ry="2.8" fill="#FBBF24" />
                  <path
                    d="M5 6.5V12C5 13.55 8.13 14.8 12 14.8C15.87 14.8 19 13.55 19 12V6.5"
                    fill="#F59E0B"
                  />
                  <path
                    d="M5 12V17.5C5 19.05 8.13 20.3 12 20.3C15.87 20.3 19 19.05 19 17.5V12"
                    fill="#D97706"
                  />
                  <ellipse cx="12" cy="6.5" rx="7" ry="2.8" fill="#FCD34D" />
                </svg>
                <span className="text-[10.5px] font-medium leading-tight text-[#E4E4E7]">
                  Demo Data
                </span>
              </button>
            </div>

            <input
              ref={excelInputRef}
              type="file"
              accept=".csv,.xlsx,.xls"
              className="hidden"
              onChange={handleFileChange}
            />
            <input
              ref={pdfInputRef}
              type="file"
              accept=".pdf"
              className="hidden"
              onChange={handleFileChange}
            />
            <input
              ref={wordInputRef}
              type="file"
              accept=".docx"
              className="hidden"
              onChange={handleFileChange}
            />
          </section>

          {/* UPLOADED FILE Section */}
          <section className="flex flex-col gap-2.5">
            <h2 className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[#71717A]">
              UPLOADED FILE
            </h2>
            <div className="flex items-center gap-2.5 rounded-[10px] border border-[#323236] bg-[#27272A] p-3">
              <div className="flex h-[34px] w-[34px] shrink-0 items-center justify-center rounded-lg border border-[#3F3F46] bg-[#1F1F23] text-[#A1A1AA]">
                <FileSpreadsheet className="h-[17px] w-[17px]" />
              </div>
              <div className="flex min-w-0 flex-col gap-0.5">
                <div className="truncate text-[12.5px] font-semibold text-[#FAFAFA]">
                  {fileMeta.loaded
                    ? `${fileMeta.filename} • ${fileMeta.file_size}`
                    : 'No dataset selected'}
                </div>
                <div className="text-[11.5px] text-[#A1A1AA]">
                  {fileMeta.loaded
                    ? `${formatRowCount(fileMeta.row_count)} rows • ${fileMeta.col_count} columns`
                    : 'Choose a source above or load Demo Data'}
                </div>
              </div>
            </div>
          </section>

          {/* SCHEMA Section */}
          <section className="flex flex-col gap-2.5">
            <h2 className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[#71717A]">
              SCHEMA
            </h2>
            <div className="flex flex-wrap gap-1.5">
              {fileMeta.schema && fileMeta.schema.length > 0 ? (
                fileMeta.schema.map((col) => (
                  <button
                    key={col}
                    type="button"
                    onClick={() => onInsertColumn(col)}
                    title={`Insert "${col}" into prompt`}
                    className="rounded-full border border-[#3F3F46] bg-[#222226] px-2.5 py-1 text-[11.5px] font-medium text-[#D4D4D8] transition hover:border-[#F97316] hover:text-white"
                  >
                    {col}
                  </button>
                ))
              ) : (
                <span className="text-xs text-[#71717A]">
                  Upload a file to detect columns
                </span>
              )}
            </div>
          </section>
        </div>

        {/* Footer */}
        <footer className="mt-4 flex items-center justify-end border-t border-[#27272A] pt-3.5">
          <button
            type="button"
            onClick={onClearChat}
            title="Clear conversation"
            className="rounded-lg p-1.5 text-[#71717A] transition hover:bg-[#27272A] hover:text-[#FAFAFA]"
          >
            <Trash2 className="h-4 w-4" />
          </button>
        </footer>
      </aside>
    </>
  )
}
