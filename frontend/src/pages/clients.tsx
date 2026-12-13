import { useRef, useState } from 'react'
import { Switch } from '../components/liquid-glass/controls/Switch'
import { ago, api, confirmBox, date, duration, size, type Client, type Day, type Term } from '../api'
import { Btn, Chart, Dot, Loading, Row, TermPicker, Title, run, toast, useLoad } from '../ui'

const state = (c: Client) => (c.blocked ? 'off' : c.online ? 'on' : '')

export function ClientList({ open, add }: { open: (name: string) => void; add: () => void }) {
  const { data, error } = useLoad<Client[]>('clients')
  const [query, setQuery] = useState('')
  if (!data) return <Loading error={error} />
  const found = data.filter(c => c.name.toLowerCase().includes(query.toLowerCase()))
  return (
    <>
      <h1 className="mb-3 px-1 text-2xl font-bold">Клиенты · {data.length}</h1>
      <Btn color="green" onClick={add}>➕ Добавить клиента</Btn>
      <input className="field my-3" type="search" placeholder="Поиск по имени" value={query} onChange={e => setQuery(e.target.value)} />
      {found.map(c => {
        const used = c.month_rx + c.month_tx
        return (
          <button key={c.name} className="panel mb-3 block w-full text-left" onClick={() => open(c.name)}>
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center font-semibold"><Dot state={state(c)} /><span className="truncate">{c.name}</span></div>
                <div className="hint">{c.blocked ? (c.blocked === 'limit' ? 'отключён: лимит' : 'отключён') : c.online ? 'в сети' : ago(c.last_seen)} · до: {date(c.expires_at)}</div>
              </div>
              <div className="hint shrink-0 text-right"><div>{size(used)}</div><div>{duration(c.month_online)}</div></div>
            </div>
            {c.limit_bytes > 0 && <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-neutral-500/20">
              <div className="h-full rounded-full bg-gradient-to-r from-emerald-500 to-orange-400" style={{ width: `${Math.min(100, (used / c.limit_bytes) * 100)}%` }} />
            </div>}
          </button>
        )
      })}
      {!found.length && <p className="hint p-6 text-center">Никого не найдено</p>}
    </>
  )
}

export function ClientCard({ name, renamed, removed }: { name: string; renamed: (n: string) => void; removed: () => void }) {
  const path = 'clients/' + encodeURIComponent(name)
  const { data: c, error, reload } = useLoad<Client & { history: Day[] }>(path)
  const term = useRef<Term | null>({ term: '30d' })
  const [limit, setLimit] = useState<string | null>(null)
  const [newName, setNewName] = useState(name)
  const [config, setConfig] = useState<{ conf: string; qr: string | null } | null>(null)
  if (!c) return <Loading error={error} />
  const act = async (what: string, data: object = {}) => { await api(`${path}/${what}`, data) }
  const expiry = async (mode: 'set' | 'extend') => {
    const t = term.current
    if (!t) throw new Error('Укажите срок')
    await act('expiry', t.term || t.until ? { mode, ...t } : { mode: 'clear' })
    await reload()
    toast('Срок обновлён')
  }
  const limitValue = limit ?? (c.limit_bytes ? String(+(c.limit_bytes / 1073741824).toFixed(2)) : '')
  return (
    <>
      <h1 className="mb-3 flex items-center px-1 text-2xl font-bold break-all"><Dot state={state(c)} />{name}</h1>
      <div className="panel">
        <div className="line flex items-center justify-between py-2">
          <span>{c.blocked ? (c.blocked === 'limit' ? 'Отключён по лимиту' : 'Отключён') : 'Доступ включён'}</span>
          <Switch label={c.blocked ? "Выкл" : "Вкл"} checked={!c.blocked} onChange={on => run(async () => { await act('block', { blocked: !on }); await reload() })} />
        </div>
        <Row label="Был в сети" value={c.online ? 'сейчас' : ago(c.last_seen)} />
        <Row label="IP в VPN" value={c.ip} />
        <Row label="Действует до" value={date(c.expires_at)} />
      </div>
      <Title>Использование за месяц</Title>
      <div className="panel mb-3">
        <Row label="Скачано" value={size(c.month_tx)} />
        <Row label="Отправлено" value={size(c.month_rx)} />
        <Row label="Время в сети" value={duration(c.month_online)} />
        <Row label="Всего" value={`${size(c.total_rx + c.total_tx)} · ${duration(c.total_online)}`} />
      </div>
      <Chart history={c.history} title="Трафик" value={d => d.rx + d.tx} gradient="from-violet-600 to-sky-400" />
      <Title>Конфиг</Title>
      <div className="panel space-y-3">
        <Btn color="blue" onClick={async () => { await act('send'); toast('Отправил в чат с ботом') }}>📨 Прислать файлом в чат</Btn>
        <Btn onClick={async () => setConfig(await api(path + '/config'))}>Показать QR и текст</Btn>
        {config?.qr && <img className="w-full rounded-2xl bg-white p-2" alt="QR" src={'data:image/png;base64,' + config.qr} />}
        {config && <pre className="text-[11px] break-all whitespace-pre-wrap select-all">{config.conf}</pre>}
      </div>
      <Title>Срок</Title>
      <div className="panel space-y-3">
        <TermPicker onChange={t => (term.current = t)} />
        <Btn color="green" onClick={() => expiry('set')}>Задать этот срок</Btn>
        <Btn onClick={async () => {
          if (!term.current?.term) throw new Error('Продлить можно на готовый или свой срок')
          await expiry(c.expires_at ? 'extend' : 'set')
        }}>Прибавить к текущему</Btn>
        <p className="hint">Когда срок истечёт, клиент удаляется.</p>
      </div>
      <Title>Лимит трафика</Title>
      <div className="panel space-y-3">
        <input className="field" inputMode="decimal" placeholder="ГБ в месяц, пусто: без лимита" value={limitValue} onChange={e => setLimit(e.target.value)} />
        <Btn color="orange" onClick={async () => { await act('limit', { limit_gb: limitValue || 0 }); await reload(); toast('Лимит сохранён') }}>Сохранить лимит</Btn>
      </div>
      <Title>Управление</Title>
      <div className="panel space-y-3">
        <input className="field" value={newName} maxLength={63} autoCapitalize="off" autoComplete="off" onChange={e => setNewName(e.target.value)} />
        <Btn onClick={async () => { await act('rename', { new: newName.trim() }); renamed(newName.trim()) }}>✏️ Переименовать</Btn>
        <Btn color="blue" onClick={async () => {
          if (await confirmBox('Перевыпустить? Конфиг нужно будет импортировать заново.')) { await act('regen'); toast('Готово') }
        }}>🔁 Перевыпустить конфиг</Btn>
        <Btn color="red" onClick={async () => {
          if (await confirmBox(`Удалить ${name}? Его конфиг перестанет работать.`)) { await act('delete'); removed() }
        }}>🗑 Удалить клиента</Btn>
      </div>
    </>
  )
}

export function AddClient({ created }: { created: (name: string) => void }) {
  const [name, setName] = useState('')
  const [limit, setLimit] = useState('')
  const term = useRef<Term | null>({})
  return (
    <>
      <h1 className="mb-3 px-1 text-2xl font-bold">Новый клиент</h1>
      <div className="panel">
        <input className="field" placeholder="Имя, например Ivan_Phone" maxLength={63} autoCapitalize="off" autoComplete="off" value={name} onChange={e => setName(e.target.value)} />
        <p className="hint mt-1">Латиница, цифры, _ и -</p>
      </div>
      <Title>Срок</Title>
      <div className="panel"><TermPicker onChange={t => (term.current = t)} /></div>
      <Title>Лимит</Title>
      <div className="panel mb-4"><input className="field" inputMode="decimal" placeholder="ГБ в месяц (необязательно)" value={limit} onChange={e => setLimit(e.target.value)} /></div>
      <Btn color="green" onClick={async () => {
        if (!term.current) throw new Error('Укажите срок')
        await api('clients', { name: name.trim(), limit_gb: limit || 0, ...term.current })
        toast('Клиент создан')
        created(name.trim())
      }}>Создать</Btn>
    </>
  )
}
