import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { GlassButton } from './components/liquid-glass/glass-button'
import { GlassTabs } from './components/liquid-glass/glass-tabs'
import { api, size, tg, type Day, type Term } from './api'

export const COLORS = {
  violet: 'bg-violet-600 text-white', blue: 'bg-sky-600 text-white', green: 'bg-emerald-600 text-white',
  orange: 'bg-orange-500 text-white', red: 'bg-rose-600 text-white',
}

let showToast: (text: string) => void = () => {}
export function Toast() {
  const [text, setText] = useState('')
  showToast = setText
  useEffect(() => {
    if (!text) return
    const timer = setTimeout(() => setText(''), 3500)
    return () => clearTimeout(timer)
  }, [text])
  return text ? <div role="status" className="fixed inset-x-4 bottom-24 z-50 rounded-2xl bg-neutral-900/95 p-3 text-center text-white shadow-xl">{text}</div> : null
}
export const toast = (text: string) => showToast(text)

export async function run(work: () => Promise<unknown>) {
  try { await work(); tg.HapticFeedback.notificationOccurred('success') }
  catch (e) { toast((e as Error).message); tg.HapticFeedback.notificationOccurred('error') }
}

/** Стеклянная кнопка: пока действие идёт, повторно не нажимается. */
export function Btn({ children, color = 'violet', onClick, className = '' }: {
  children: ReactNode; color?: keyof typeof COLORS; onClick: () => Promise<unknown> | unknown; className?: string
}) {
  const [busy, setBusy] = useState(false)
  return (
    <GlassButton material="tinted" size="lg" disabled={busy} className={`w-full ${COLORS[color]} ${className}`}
      onClick={async () => { setBusy(true); await run(async () => onClick()); setBusy(false) }}>
      {busy ? '…' : children}
    </GlassButton>
  )
}

export function useLoad<T>(path: string) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const reload = useCallback(async () => {
    try { setData(await api<T>(path)); setError('') }
    catch (e) { setError((e as Error).message) }
  }, [path])
  useEffect(() => { setData(null); reload() }, [reload])
  return { data, error, reload }
}

export const Loading = ({ error }: { error: string }) => <p className="hint p-10 text-center">{error || 'Загрузка…'}</p>
export const Title = ({ children }: { children: ReactNode }) => <h2 className="title">{children}</h2>
export const Row = ({ label, value }: { label: ReactNode; value: ReactNode }) => (
  <div className="line flex items-center justify-between gap-3 py-2.5"><span>{label}</span><span className="hint text-right">{value}</span></div>
)
export const Dot = ({ state }: { state: 'on' | 'off' | '' }) => (
  <span className={`mr-2 inline-block size-2.5 shrink-0 rounded-full ${state === 'on' ? 'bg-emerald-500 shadow-[0_0_8px] shadow-emerald-400' : state === 'off' ? 'bg-rose-500' : 'bg-neutral-400/60'}`} />
)

export function Chart({ history, value, title, format = size, gradient }: {
  history: Day[]; value: (d: Day) => number; title: string; format?: (n: number) => string; gradient: string
}) {
  const max = Math.max(1, ...history.map(value))
  return (
    <div className="panel mb-3">
      <div className="hint">{title} за 30 дней · максимум {format(max)}</div>
      <div className="mt-3 flex h-24 items-end gap-[2px]">
        {history.map(d => (
          <button key={d.day} aria-label={`${d.day}: ${format(value(d))}`} onClick={() => toast(`${d.day}: ${format(value(d))}`)}
            className={`min-h-[3px] flex-1 rounded-full bg-gradient-to-t ${gradient}`} style={{ height: `${(value(d) / max) * 100}%` }} />
        ))}
      </div>
    </div>
  )
}

const PRESETS: [string, string][] = [['', 'Навсегда'], ['1d', '1 день'], ['7d', '7 дней'], ['30d', '30 дней'], ['90d', '3 месяца'], ['180d', 'Полгода'], ['365d', 'Год']]
const today = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 10) }

/** Готовый срок, свой (любое число) или дата из календаря. null: ввод не закончен. */
export function TermPicker({ onChange, forever = true }: { onChange: (t: Term | null) => void; forever?: boolean }) {
  const [mode, setMode] = useState<'ready' | 'custom' | 'date'>('ready')
  const [preset, setPreset] = useState(forever ? '' : '30d')
  const [num, setNum] = useState('45')
  const [unit, setUnit] = useState('d')
  const [until, setUntil] = useState('')
  useEffect(() => {
    if (mode === 'ready') onChange(preset ? { term: preset } : {})
    else if (mode === 'date') onChange(until ? { until } : null)
    else onChange(/^[1-9]\d{0,4}$/.test(num) ? { term: unit === 'm' ? `${Number(num) * 30}d` : num + unit } : null)
  }, [mode, preset, num, unit, until])
  return (
    <div className="space-y-3">
      <GlassTabs aria-label="Как задать срок" value={mode} onValueChange={setMode}
        options={[{ value: 'ready', label: 'Готовые' }, { value: 'custom', label: 'Свой' }, { value: 'date', label: 'До даты' }]} />
      {mode === 'ready' && <div className="flex flex-wrap gap-2">
        {PRESETS.filter(([v]) => forever || v).map(([v, label]) => (
          <button key={label} type="button" className="chip" aria-pressed={preset === v} onClick={() => setPreset(v)}>{label}</button>
        ))}
      </div>}
      {mode === 'custom' && <div className="flex gap-2">
        <input className="field" inputMode="numeric" value={num} onChange={e => setNum(e.target.value)} aria-label="Сколько" />
        <select className="field" value={unit} onChange={e => setUnit(e.target.value)} aria-label="Единица">
          <option value="h">часов</option><option value="d">дней</option><option value="w">недель</option><option value="m">месяцев (по 30 дней)</option>
        </select>
      </div>}
      {mode === 'date' && <div>
        <input className="field" type="date" min={today()} value={until} onChange={e => setUntil(e.target.value)} aria-label="Действует до" />
        <p className="hint mt-1">Выберите в календаре или впишите. Работает до конца этого дня (время сервера).</p>
      </div>}
    </div>
  )
}
