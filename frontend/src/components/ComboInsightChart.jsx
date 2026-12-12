import React from 'react'
import {
  Bar,
  Cell,
  ComposedChart,
  LabelList,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

function formatCompact(val, isCurrency) {
  const num = Number(val)
  if (Number.isNaN(num)) return String(val)
  const prefix = isCurrency ? '$' : ''
  const abs = Math.abs(num)
  if (abs >= 1_000_000) return `${prefix}${(num / 1_000_000).toFixed(1)}M`
  if (abs >= 1_000) return `${prefix}${(num / 1_000).toFixed(1)}K`
  if (Number.isInteger(num) && !isCurrency) return `${num}`
  return `${prefix}${num.toFixed(0)}`
}

export default function ComboInsightChart({ chartData, chartContainerRef }) {
  if (!chartData || !chartData.labels?.length) return null

  const { labels, bar_values, line_values, bar_label, line_label, is_currency, title } =
    chartData

  const maxBar = Math.max(...bar_values, 0)
  const isPercentLine = String(line_label || '').includes('%')

  const data = labels.map((label, idx) => ({
    name: label,
    barValue: bar_values[idx] ?? 0,
    lineValue: line_values[idx] ?? 0,
  }))

  return (
    <div
      ref={chartContainerRef}
      className="flex min-h-[275px] flex-col gap-2.5 rounded-xl border border-[#E4E4E7] bg-white p-4"
    >
      <div className="text-[13.5px] font-semibold text-[#18181B]">
        {title || 'Performance Breakdown'}
      </div>
      <div className="h-[225px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={data}
            margin={{ top: 26, right: 12, left: 6, bottom: 4 }}
          >
            <XAxis
              dataKey="name"
              axisLine={false}
              tickLine={false}
              interval={0}
              tick={{ fill: '#52525B', fontSize: 11, fontWeight: 500 }}
              tickFormatter={(v) =>
                String(v).length > 14 ? `${String(v).slice(0, 12)}…` : String(v)
              }
            />
            <YAxis
              yAxisId="left"
              hide
              domain={[0, maxBar > 0 ? Math.ceil(maxBar * 1.28) : 'auto']}
            />
            <YAxis
              yAxisId="right"
              orientation="right"
              hide
              domain={[0, (dataMax) => Math.ceil((dataMax || 1) * 1.35)]}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: '#18181B',
                border: 'none',
                borderRadius: '8px',
                color: '#FAFAFA',
                fontSize: '12px',
              }}
              labelStyle={{ color: '#A1A1AA', marginBottom: '4px' }}
              formatter={(value, name) => {
                if (name === 'barValue') {
                  return [formatCompact(value, is_currency), bar_label || 'Value']
                }
                return [
                  isPercentLine ? `${value}%` : formatCompact(value, false),
                  line_label || 'Trend',
                ]
              }}
            />
            <Bar
              yAxisId="left"
              dataKey="barValue"
              radius={[6, 6, 0, 0]}
              maxBarSize={44}
            >
              {data.map((entry, idx) => {
                const isTop = entry.barValue === maxBar && maxBar > 0
                const fill = isTop
                  ? '#F97316'
                  : idx % 2 === 0
                  ? '#475569'
                  : '#94A3B8'
                return <Cell key={`cell-${idx}`} fill={fill} />
              })}
              <LabelList
                dataKey="barValue"
                position="top"
                formatter={(v) => formatCompact(v, is_currency)}
                style={{ fill: '#18181B', fontSize: 11, fontWeight: 700 }}
              />
            </Bar>
            <Line
              yAxisId="right"
              type="monotone"
              dataKey="lineValue"
              stroke="#FB923C"
              strokeWidth={2.2}
              dot={{ r: 3.5, fill: '#F97316', stroke: '#FFFFFF', strokeWidth: 1.5 }}
              activeDot={{ r: 5, fill: '#F97316' }}
            >
              <LabelList
                dataKey="lineValue"
                position="top"
                offset={8}
                formatter={(v) =>
                  isPercentLine ? `+${v}%` : formatCompact(v, false)
                }
                style={{ fill: '#52525B', fontSize: 10.5, fontWeight: 600 }}
              />
            </Line>
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
