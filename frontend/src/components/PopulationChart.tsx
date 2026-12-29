export function PopulationChart({ values }: { values: number[] }) {
  const max = Math.max(1, ...values)
  const points = values.map((v, i) => [8 + i / Math.max(1, values.length - 1) * 284, 92 - v / max * 75])
  const line = points.map(([x,y], i) => (i ? 'L' : 'M') + x.toFixed(1) + ' ' + y.toFixed(1)).join(' ')
  const area = points.length ? line + ' L' + points[points.length - 1][0] + ' 94 L8 94 Z' : ''
  return <svg className="chart" viewBox="0 0 300 105" role="img" aria-label="Population history">
    <defs><linearGradient id="chart-fill" x1="0" x2="0" y1="0" y2="1">
      <stop offset="0%" stopColor="#46dfc5" stopOpacity=".32" /><stop offset="100%" stopColor="#46dfc5" stopOpacity=".01" />
    </linearGradient></defs>
    {[18, 43, 68, 94].map(y => <line key={y} x1="8" x2="292" y1={y} y2={y} stroke="#203447" strokeDasharray="3 4" />)}
    <path d={area} fill="url(#chart-fill)" /><path d={line} stroke="#51e4cb" strokeWidth="2" fill="none" strokeLinejoin="round" />
    {points.length > 0 && <circle cx={points[points.length-1][0]} cy={points[points.length-1][1]} r="3" fill="#9fffe9" />}
  </svg>
}
