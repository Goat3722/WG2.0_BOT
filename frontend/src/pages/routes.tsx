import { useState } from 'react'
import { GlassTabs } from '../components/liquid-glass/glass-tabs'
import { api } from '../api'
import { Btn, Loading, run, toast, useLoad } from '../ui'

type Group = { id: string; title: string; sites: string[] }
type Format = 'bat' | 'domains' | 'zip'
const MAX = 100

export function RoutesPage() {
  const { data, error } = useLoad<Group[]>('routes')
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [open, setOpen] = useState('')
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState<'nets' | 'ips'>('nets')
  const [busy, setBusy] = useState('')
  if (!data) return <Loading error={error} />
  const q = query.trim().toLowerCase()
  const toggle = (sites: string[], on: boolean) => {
    const next = new Set(picked)
    sites.forEach(s => (on ? next.add(s) : next.delete(s)))
    if (next.size > MAX) toast(`Не больше ${MAX} сервисов за раз`)
    else setPicked(next)
  }
  // Так же сервер называет файлы: один сервис — его имя, несколько — категория
  const names = data.flatMap(g => {
    const chosen = g.sites.filter(s => picked.has(s))
    return chosen.length ? [chosen.length === 1 ? chosen[0] : g.title] : []
  })
  const send = async (format: Format, sites = [...picked]) => {
    if (!sites.length) throw new Error('Сначала выберите сервисы')
    const res = await api<{ info: string; files: string[] }>('routes/send', { sites, format, mode })
    toast(`В чате: ${res.files.join(', ')}. ${res.info}`)
  }
  return (
    <>
      <h1 className="px-1 text-2xl font-semibold">Маршруты</h1>
      <p className="hint mb-3 px-1">Что роутер будет пускать через VPN. Выбрано сервисов: {picked.size}</p>
      <input className="field mb-3" type="search" placeholder="Найти сервис" value={query} onChange={e => setQuery(e.target.value)} />
      <div className="panel !py-1">
        {data.map(g => {
          const sites = q ? g.sites.filter(s => s.includes(q)) : g.sites
          if (!sites.length) return null
          const count = g.sites.filter(s => picked.has(s)).length
          const expanded = !!q || open === g.id
          return (
            <div key={g.id} className="line py-3">
              <button className="flex w-full items-center justify-between" aria-expanded={expanded} onClick={() => setOpen(open === g.id ? '' : g.id)}>
                <span>{g.title}</span><span className="hint">{count ? `${count} из ` : ''}{g.sites.length} {expanded ? '▴' : '▾'}</span>
              </button>
              {expanded && <>
                <p className="hint mt-2">Название — отметить, стрелка — скачать только этот сервис.</p>
                <div className="my-3 flex flex-wrap gap-2">
                  {sites.map(s => (
                    <span key={s} className="chip chip-split" aria-pressed={picked.has(s)}>
                      <button type="button" aria-pressed={picked.has(s)} onClick={() => toggle([s], !picked.has(s))}>{s}</button>
                      <button type="button" aria-label={`Скачать ${s}`} disabled={!!busy}
                        onClick={async () => { setBusy(s); await run(() => send('bat', [s])); setBusy('') }}>
                        {busy === s ? '…' : <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M12 4v11m-5-5l5 5 5-5M5 20h14" /></svg>}
                      </button>
                    </span>
                  ))}
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <Btn onClick={() => toggle(sites, !sites.every(s => picked.has(s)))}>{sites.every(s => picked.has(s)) ? 'Снять все' : 'Выбрать все'}</Btn>
                  <Btn onClick={() => send('bat', g.sites)}>Скачать всю</Btn>
                </div>
              </>}
            </div>
          )
        })}
      </div>
      <div className="panel mt-3 space-y-2">
        <GlassTabs aria-label="Точность" value={mode} onValueChange={setMode} options={[{ value: 'nets', label: 'Подсети' }, { value: 'ips', label: 'Точные IP' }]} />
        <p className="hint">«Подсети» надёжнее. «Точные IP» меньше задевают чужие сайты, но строк в десятки раз больше.</p>
        {names.length > 0 && <p className="hint">Придут файлы: {names.map(n => `${n}.bat`).join(', ')}</p>}
        <Btn kind="main" onClick={() => send('bat')}>Файл маршрутов .bat</Btn>
        <Btn onClick={() => send('domains')}>Список доменов</Btn>
        <Btn onClick={() => send('zip')}>Архив по папкам</Btn>
        {picked.size > 0 && <Btn kind="danger" onClick={() => setPicked(new Set())}>Снять выбор</Btn>}
        <p className="hint">Keenetic и Netcraze: «Маршрутизация» → «Загрузить из файла», интерфейс — ваше VPN-подключение.</p>
      </div>
    </>
  )
}
