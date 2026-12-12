import { useEffect, useRef } from 'react'
import { createChart } from 'lightweight-charts'

function emaSeries(values: number[], p: number) {
  const k = 2 / (p + 1); const out: any[] = []; let prev: number | null = null
  values.forEach((v, i) => { if (i < p - 1) return; if (prev === null) { prev = values.slice(0, p).reduce((a, b) => a + b, 0) / p } else prev = (v - prev) * k + prev; out.push({ time: 0, value: prev }) })
  return out
}

export default function Chart({ bars, dark }: { bars: any[]; dark: boolean }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!ref.current || !bars.length) return
    const chart = createChart(ref.current, { height: 360, layout: { background: { color: 'transparent' }, textColor: dark ? '#cbd5e1' : '#334155' }, grid: { vertLines: { color: 'rgba(148,163,184,.15)' }, horzLines: { color: 'rgba(148,163,184,.15)' } }, rightPriceScale: { borderColor: 'rgba(148,163,184,.4)' }, timeScale: { borderColor: 'rgba(148,163,184,.4)' } })
    const candle: any = (chart as any).addCandlestickSeries({ upColor: '#10b981', downColor: '#ef4444', wickUpColor: '#10b981', wickDownColor: '#ef4444', borderVisible: false })
    candle.setData(bars.map(b => ({ time: b.date, open: b.open, high: b.high, low: b.low, close: b.close })))
    const closes = bars.map(b => b.close)
    for (const [p, color] of [[20, '#f59e0b'], [50, '#38bdf8']] as const) {
      const s = emaSeries(closes, p).map((x, idx) => ({ time: bars[idx + p - 1].date, value: x.value })).filter((x: any) => x.time)
      const line: any = (chart as any).addLineSeries({ color, lineWidth: 1, priceLineVisible: false })
      line.setData(s)
    }
    chart.timeScale().fitContent()
    const ro = new ResizeObserver(() => { if (ref.current) chart.applyOptions({ width: ref.current.clientWidth }) })
    if (ref.current) ro.observe(ref.current)
    return () => { ro.disconnect(); chart.remove() }
  }, [bars, dark])
  return <div ref={ref} className="w-full" aria-label="Price chart with EMA20 and EMA50" />
}
