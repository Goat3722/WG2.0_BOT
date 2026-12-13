import { useState } from 'react'
import { GlassTabs } from '../components/liquid-glass/glass-tabs'
import { api } from '../api'
import { Btn, Loading, toast, useLoad } from '../ui'

type Group = { id: string; title: string; sites: string[] }
const MAX = 60

export function RoutesPage() {
  const { data, error } = useLoad<Group[]>('routes')
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [open, setOpen] = useState('')
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState<'nets' | 'ips'>('nets')
  if (!data) return <Loading error={error} />
  const q = query.trim().toLowerCase()
  const toggle = (sites: string[], on: boolean) => {
    const next = new Set(picked)
    sites.forEach(s => (on ? next.add(s) : next.delete(s)))
    if (next.size > MAX) toast(`Не больше ${MAX} сервисов за раз`)
    else setPicked(next)
  }
  const send = async (format: 'bat' | 'domains' | 'zip') => {
    if (!picked.size) throw new Error('Сначала выберите сервисы')
    const res = await api<{ info: string }>('routes/send', { sites: [...picked], format, mode })
    toast('Отправил в чат. ' + res.info)
  }
  return (
    <>
      <h1 className="mb-1 px-1 text-2xl font-bold">Маршруты</h1>
      <p className="hint mb-3 px-1">Для роутера: что пускать через VPN. Выбрано: {picked.size}</p>
      <input className="field mb-3" type="search" placeholder="Найти сервис" value={query} onChange={e => setQuery(e.target.value)} />
      {data.map(g => {
        const sites = q ? g.sites.filter(s => s.includes(q)) : g.sites
        if (!sites.length) return null
        const count = g.sites.filter(s => picked.has(s)).length
        const expanded = !!q || open === g.id
        return (
          <div key={g.id} className="panel mb-3">
            <button className="flex w-full items-center justify-between font-semibold" aria-expanded={expanded} onClick={() => setOpen(open === g.id ? '' : g.id)}>
              <span>{g.title}</span><span className="hint">{count ? `${count} из ` : ''}{g.sites.length} {expanded ? '▴' : '▾'}</span>
            </button>
            {expanded && <div className="mt-3 flex flex-wrap gap-2">
              <button className="chip font-semibold" onClick={() => toggle(sites, !sites.every(s => picked.has(s)))}>Все</button>
              {sites.map(s => <button key={s} className="chip" aria-pressed={picked.has(s)} onClick={() => toggle([s], !picked.has(s))}>{s}</button>)}
            </div>}
          </div>
        )
      })}
      <div className="panel space-y-3">
        <GlassTabs aria-label="Точность" value={mode} onValueChange={setMode} options={[{ value: 'nets', label: 'Подсети' }, { value: 'ips', label: 'Точные IP' }]} />
        <p className="hint">«Подсети» захватывают больше и реже ломаются, «Точные IP» меньше задевают чужие сайты, но строк в десятки раз больше: берите их для одного-двух небольших сервисов.</p>
        <Btn color="green" onClick={() => send('bat')}>📥 Файл маршрутов .bat</Btn>
        <Btn color="blue" onClick={() => send('domains')}>🌐 Список доменов</Btn>
        <Btn color="orange" onClick={() => send('zip')}>🗂 Архив по папкам</Btn>
        {picked.size > 0 && <Btn color="red" onClick={() => setPicked(new Set())}>Снять выбор</Btn>}
        <p className="hint">Keenetic и Netcraze: «Маршрутизация» → «Загрузить из файла», интерфейс — ваше VPN-подключение.</p>
        <p className="hint">Списки: iplist.opencck.org. Ещё каталоги:{' '}
          <a className="underline" href="https://impdomain.com/services" target="_blank" rel="noreferrer">impDomain</a>,{' '}
          <a className="underline" href="https://nexnode.org/routes" target="_blank" rel="noreferrer">NexNode</a></p>
      </div>
    </>
  )
}
