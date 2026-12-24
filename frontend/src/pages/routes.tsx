import { useState } from 'react'
import { GlassTabs } from '../components/liquid-glass/glass-tabs'
import { api } from '../api'
import { Btn, Loading, toast, useLoad } from '../ui'
import { Dns } from './dns'

type Group = { id: string; title: string; direct: boolean; sites: string[]; names: Record<string, string> }
type Format = 'bat' | 'domains' | 'zip'
const MAX = 150

export function RoutesPage() {
  const [tab, setTab] = useState<'routes' | 'dns'>('routes')
  return (
    <>
      <h1 className="mb-2 px-1 text-2xl font-semibold">{tab === 'dns' ? 'DNS' : 'Маршруты'}</h1>
      <div className="mb-3"><GlassTabs aria-label="Раздел" value={tab} onValueChange={setTab} options={[{ value: 'routes', label: 'Маршруты' }, { value: 'dns', label: 'DNS' }]} /></div>
      {/* Список маршрутов не размонтируется, чтобы выбор не пропадал */}
      <div hidden={tab !== 'routes'}><Sites /></div>
      {tab === 'dns' && <Dns />}
    </>
  )
}

function Sites() {
  const { data, error } = useLoad<Group[]>('routes')
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [open, setOpen] = useState('')
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState<'nets' | 'ips'>('nets')
  if (!data) return <Loading error={error} />
  const q = query.trim().toLowerCase()
  const labels: Record<string, string> = Object.assign({}, ...data.map(g => g.names))
  const label = (s: string) => labels[s] ?? s
  const toggle = (sites: string[], on: boolean) => {
    const next = new Set(picked)
    sites.forEach(s => (on ? next.add(s) : next.delete(s)))
    if (next.size > MAX) toast(`Не больше ${MAX} сервисов за раз`)
    else setPicked(next)
  }
  // Так же сервер называет файлы: один сервис — его имя, несколько — категория
  const names = data.flatMap(g => {
    const chosen = g.sites.filter(s => picked.has(s))
    return chosen.length ? [chosen.length === 1 ? label(chosen[0]) : g.title] : []
  })
  const send = async (format: Format, sites = [...picked]) => {
    if (!sites.length) throw new Error('Сначала выберите сервисы')
    const res = await api<{ info: string; files: string[] }>('routes/send', { sites, format, mode })
    toast(`В чате: ${res.files.join(', ')}. ${res.info}`)
  }
  return (
    <>
      <p className="hint mb-3 px-1">Что роутер будет пускать через VPN. Выбрано сервисов: {picked.size} из {data.reduce((n, g) => n + g.sites.length, 0)}</p>
      <input className="field mb-3" type="search" placeholder="Найти сервис" value={query} onChange={e => setQuery(e.target.value)} />
      <div className="panel !py-1">
        {data.map(g => {
          const sites = q ? g.sites.filter(s => (s + ' ' + label(s)).toLowerCase().includes(q)) : g.sites
          if (!sites.length) return null
          const chosen = g.sites.filter(s => picked.has(s))
          const count = chosen.length
          const expanded = !!q || open === g.id
          return (
            <div key={g.id} className="line py-3">
              <button className="flex w-full items-center justify-between" aria-expanded={expanded} onClick={() => setOpen(open === g.id ? '' : g.id)}>
                <span>{g.title}</span><span className="hint">{count ? `${count} из ` : ''}{g.sites.length} {expanded ? '▴' : '▾'}</span>
              </button>
              {expanded && <>
                <div className="my-3 flex flex-wrap gap-2">
                  {sites.map(s => <button key={s} type="button" className="chip" aria-pressed={picked.has(s)} onClick={() => toggle([s], !picked.has(s))}>{label(s)}</button>)}
                </div>
                {g.direct && <p className="hint mb-2">Российские сайты обычно пускают напрямую: при загрузке файла выберите подключение провайдера, а не VPN.</p>}
                <div className="row3 grid grid-cols-3 gap-2">
                  <Btn onClick={() => toggle(sites, !sites.every(s => picked.has(s)))}>{sites.every(s => picked.has(s)) ? 'Снять все' : 'Выбрать все'}</Btn>
                  <Btn onClick={() => send('bat', g.sites)}>Скачать всю</Btn>
                  <Btn kind="main" onClick={() => send('bat', chosen)}>Скачать{count ? ` (${count})` : ''}</Btn>
                </div>
              </>}
            </div>
          )
        })}
      </div>
      {q && !data.some(g => g.sites.some(s => (s + ' ' + label(s)).toLowerCase().includes(q))) && <p className="hint mt-2 px-1">Ничего не нашлось.</p>}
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
