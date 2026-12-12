import React, { useRef, useState } from 'react'
import { Download, FileText, MessageSquare, Check } from 'lucide-react'
import ComboInsightChart from './ComboInsightChart'

function renderFormattedText(text) {
  const lines = String(text || '').split('\n').filter((l) => l.trim().length > 0)
  const blocks = []
  let bullets = []

  const flushBullets = (keyPrefix) => {
    if (bullets.length > 0) {
      blocks.push(
        <ul key={`${keyPrefix}-ul`} className="mt-2 list-disc space-y-1 pl-5">
          {bullets.map((b, i) => (
            <li key={i}>{formatInlineBold(b)}</li>
          ))}
        </ul>
      )
      bullets = []
    }
  }

  lines.forEach((raw, idx) => {
    const line = raw.trim()
    if (line.startsWith('* ') || line.startsWith('- ')) {
      bullets.push(line.slice(2))
    } else {
      flushBullets(idx)
      blocks.push(
        <p key={`p-${idx}`} className={idx > 0 ? 'mt-1.5' : ''}>
          {formatInlineBold(line)}
        </p>
      )
    }
  })
  flushBullets('end')
  return blocks
}

function formatInlineBold(text) {
  const parts = String(text).split(/(\*\*.*?\*\*)/g)
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={i} className="font-semibold text-[#18181B]">
          {part.slice(2, -2)}
        </strong>
      )
    }
    return <React.Fragment key={i}>{part}</React.Fragment>
  })
}

export default function InsightCard({
  turn,
  turnId,
  onExportCsv,
  onAddToReport,
  onFollowUp,
  onToast,
}) {
  const chartContainerRef = useRef(null)
  const [addedToReport, setAddedToReport] = useState(false)

  const hasChart = Boolean(turn.chart_data && turn.chart_data.labels?.length)
  const kpis = turn.kpi_summary || []

  const handleDownloadChart = () => {
    const svg = chartContainerRef.current?.querySelector('svg')
    if (!svg) {
      onToast('No chart available in this response.')
      return
    }
    const serializer = new XMLSerializer()
    const svgStr = serializer.serializeToString(svg)
    const svgBlob = new Blob([svgStr], { type: 'image/svg+xml;charset=utf-8' })
    const url = URL.createObjectURL(svgBlob)
    const img = new Image()
    img.onload = () => {
      const canvas = document.createElement('canvas')
      canvas.width = svg.clientWidth * 2 || 1000
      canvas.height = svg.clientHeight * 2 || 500
      const ctx = canvas.getContext('2d')
      ctx.fillStyle = '#FFFFFF'
      ctx.fillRect(0, 0, canvas.width, canvas.height)
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
      URL.revokeObjectURL(url)
      const a = document.createElement('a')
      a.href = canvas.toDataURL('image/png')
      a.download = `chart_${turnId}.png`
      a.click()
    }
    img.src = url
  }

  const handleAddReport = () => {
    onAddToReport({ question: turn.question, answer: turn.answer_text })
    setAddedToReport(true)
  }

  return (
    <div className="flex flex-col gap-4">
      {/* User Query Bubble (Right Aligned #F4F4F5) */}
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-[14px] bg-[#F4F4F5] px-[18px] py-[13px] text-[14px] font-medium leading-[1.45] text-[#18181B] sm:max-w-[68%]">
          {turn.question}
        </div>
      </div>

      {/* AI Response Card */}
      <article className="flex flex-col gap-4 rounded-[14px] border border-[#E4E4E7] bg-white px-5 pb-3.5 pt-[18px] shadow-[0_1px_3px_rgba(0,0,0,0.03)]">
        <div className="text-[14px] leading-[1.6] text-[#27272A]">
          {renderFormattedText(turn.answer_text)}
        </div>

        {(hasChart || kpis.length > 0) && (
          <div
            className={`grid gap-4 ${
              hasChart ? 'grid-cols-1 lg:grid-cols-[1.28fr_0.92fr]' : 'grid-cols-1'
            }`}
          >
            {hasChart && (
              <ComboInsightChart
                chartData={turn.chart_data}
                chartContainerRef={chartContainerRef}
              />
            )}

            {kpis.length > 0 && (
              <div className="flex flex-col justify-between divide-y divide-[#E4E4E7] overflow-hidden rounded-xl border border-[#E4E4E7] bg-white">
                {kpis.slice(0, 3).map((kpi, idx) => (
                  <div
                    key={idx}
                    className="flex flex-1 flex-col justify-center gap-1 px-[18px] py-4"
                  >
                    {idx === 0 ? (
                      <>
                        <div className="text-[22px] font-bold tracking-[-0.02em] text-[#18181B]">
                          {kpi.value}
                        </div>
                        <div className="text-xs font-medium text-[#71717A]">
                          {kpi.label}
                        </div>
                        {kpi.subtext && (
                          <div className="text-xs font-semibold text-[#10B981]">
                            {kpi.subtext}
                          </div>
                        )}
                      </>
                    ) : (
                      <>
                        <div className="text-xs font-medium text-[#71717A]">
                          {kpi.label}
                        </div>
                        <div className="text-[15px] font-bold text-[#18181B]">
                          {kpi.value}
                        </div>
                        {kpi.subtext && (
                          <div className="text-xs font-medium text-[#71717A]">
                            {kpi.subtext}
                          </div>
                        )}
                      </>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Action Bar */}
        <div className="flex flex-wrap items-center gap-2 pt-1 text-xs font-medium text-[#71717A]">
          <button
            type="button"
            onClick={() => onExportCsv(turn.export_rows, `insight_${turnId}`)}
            className="inline-flex items-center gap-1.5 rounded-md px-1.5 py-1 transition hover:bg-[#F4F4F5] hover:text-[#18181B]"
          >
            <Download className="h-3.5 w-3.5" />
            <span>Export CSV</span>
          </button>
          <span className="text-[#D4D4D8]">•</span>
          <button
            type="button"
            onClick={handleDownloadChart}
            className="inline-flex items-center gap-1.5 rounded-md px-1.5 py-1 transition hover:bg-[#F4F4F5] hover:text-[#18181B]"
          >
            <Download className="h-3.5 w-3.5" />
            <span>Download Chart</span>
          </button>
          <span className="text-[#D4D4D8]">•</span>
          <button
            type="button"
            onClick={handleAddReport}
            className={`inline-flex items-center gap-1.5 rounded-md px-1.5 py-1 transition hover:bg-[#F4F4F5] ${
              addedToReport
                ? 'text-[#F97316]'
                : 'hover:text-[#18181B]'
            }`}
          >
            {addedToReport ? (
              <Check className="h-3.5 w-3.5" />
            ) : (
              <FileText className="h-3.5 w-3.5" />
            )}
            <span>{addedToReport ? 'Added to Report' : 'Add to Report'}</span>
          </button>
          <span className="text-[#D4D4D8]">•</span>
          <button
            type="button"
            onClick={() => onFollowUp(turn.question)}
            className="inline-flex items-center gap-1.5 rounded-md px-1.5 py-1 transition hover:bg-[#F4F4F5] hover:text-[#18181B]"
          >
            <MessageSquare className="h-3.5 w-3.5" />
            <span>Follow-up</span>
          </button>
        </div>
      </article>
    </div>
  )
}
