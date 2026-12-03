import React from 'react'

export function LineChart({ data, xKey = 'date', yKey = 'queries', w = 620, h = 210 }) {
  if (!data?.length) return null
  const max = Math.max(1, ...data.map((d) => d[yKey])) * 1.15
  const x = (i) => 40 + (i * (w - 60)) / Math.max(1, data.length - 1)
  const y = (v) => h - 28 - (v / max) * (h - 48)
  const pts = data.map((d, i) => `${x(i)},${y(d[yKey])}`).join(' ')
  const label = (d) => d[xKey].slice(8)
  return (
    <svg viewBox={`0 0 ${w} ${h}`} width="100%" role="img" aria-label="Query volume over time">
      <defs><linearGradient id="lg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#7B2CBF" stopOpacity=".16" /><stop offset="1" stopColor="#7B2CBF" stopOpacity="0" /></linearGradient></defs>
      {[0, 1, 2, 3, 4].map((k) => {
        const yy = 20 + (k * (h - 48)) / 4
        return <g key={k}><line x1="40" x2={w - 20} y1={yy} y2={yy} stroke="#EFEDF3" /><text x="32" y={yy + 4} fontSize="10" fill="#6B6678" textAnchor="end">{Math.round(max * (1 - k / 4))}</text></g>
      })}
      <polygon points={`40,${h - 28} ${pts} ${x(data.length - 1)},${h - 28}`} fill="url(#lg)" />
      <polyline points={pts} fill="none" stroke="#7B2CBF" strokeWidth="2.2" />
      {data.map((d, i) => (
        <g key={d[xKey]}>
          <circle cx={x(i)} cy={y(d[yKey])} r="3" fill="#fff" stroke="#7B2CBF" strokeWidth="2"><title>{d[xKey]}: {d[yKey]}</title></circle>
          {(data.length <= 14 || i % 2 === 0) && <text x={x(i)} y={h - 10} fontSize="10" fill="#6B6678" textAnchor="middle">{label(d)}</text>}
        </g>
      ))}
    </svg>
  )
}

export function HBars({ items, labelKey = 'name', valueKey = 'count' }) {
  const max = Math.max(1, ...items.map((i) => i[valueKey]))
  return items.map((i) => (
    <div key={i[labelKey]} style={{ marginBottom: 12 }}>
      <div className="row" style={{ justifyContent: 'space-between' }}><span>{i[labelKey]}</span><b>{i[valueKey]}</b></div>
      <div className="bar" style={{ marginTop: 4 }}><i style={{ width: `${(i[valueKey] / max) * 100}%` }} /></div>
    </div>
  ))
}
